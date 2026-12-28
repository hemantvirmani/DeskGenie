"""Move files to the Recycle Bin (Trash on macOS and Linux), never deleting them for good."""

import sys

from resources.error_strings import DesktopToolErrors as DTE

_E_FAIL = -2147467259
_FILE_IN_USE = -2144927705  # COPYENGINE_E_SHARING_VIOLATION_SRC, which Windows has no message for


def _recycle_on_windows(path: str) -> None:
    """Move a file or folder to the Recycle Bin.

    Windows deletes for good, without an error, where it has no Recycle Bin, such as on network
    drives. It says so just before each delete, and an error raised at that point stops it.
    """
    import pythoncom
    from win32com.server.exception import COMException
    from win32com.server.policy import DesignatedWrapPolicy
    from win32com.shell import shell, shellcon

    class _Sink(DesignatedWrapPolicy):
        """Receives what Windows reports while it deletes."""

        _com_interfaces_ = [shell.IID_IFileOperationProgressSink]
        _public_methods_ = [
            "StartOperations", "FinishOperations", "PreRenameItem", "PostRenameItem", "PreMoveItem", "PostMoveItem",
            "PreCopyItem", "PostCopyItem", "PreDeleteItem", "PostDeleteItem", "PreNewItem", "PostNewItem",
            "UpdateProgress", "ResetTimer", "PauseTimer", "ResumeTimer",
        ]

        def __init__(self) -> None:
            self._wrap_(self)
            self.refused = False
            self.recycled = False

        def PreDeleteItem(self, flags: int, item: object) -> None:
            """Stop the delete unless it goes to the Recycle Bin."""
            if not flags & shellcon.TSF_DELETE_RECYCLE_IF_POSSIBLE:
                self.refused = True
                raise COMException(scode=_E_FAIL)

        def PostDeleteItem(self, flags: int, item: object, result: int, recycled_item: object) -> None:
            """Note whether the item is now in the Recycle Bin."""
            self.recycled = recycled_item is not None

    pythoncom.CoInitialize()  # needed in each thread
    try:
        sink = _Sink()
        operation = pythoncom.CoCreateInstance(
            shell.CLSID_FileOperation, None, pythoncom.CLSCTX_ALL, shell.IID_IFileOperation)
        operation.SetOperationFlags(
            shellcon.FOF_NOCONFIRMATION | shellcon.FOF_NOERRORUI | shellcon.FOF_SILENT | shellcon.FOFX_EARLYFAILURE
            | 0x20000000 | 0x00080000)  # FOFX_ADDUNDORECORD and FOFX_RECYCLEONDELETE
        try:
            operation.DeleteItem(shell.SHCreateItemFromParsingName(path, None, shell.IID_IShellItem),
                                 pythoncom.WrapObject(sink, shell.IID_IFileOperationProgressSink))
            operation.PerformOperations()
        except pythoncom.com_error as e:
            reason = DTE.FILE_IN_USE if e.hresult == _FILE_IN_USE else e.strerror
            raise OSError(DTE.NO_RECYCLE_BIN if sink.refused else reason) from e
        if operation.GetAnyOperationsAborted():
            raise OSError(DTE.RECYCLE_STOPPED)
        if not sink.recycled:
            raise OSError(DTE.DELETED_FOR_GOOD)
    finally:
        pythoncom.CoUninitialize()


def recycle(path: str) -> None:
    """Move a file or folder to the Recycle Bin.

    Args:
        path: Full path, with the separators the system uses.

    Raises:
        OSError: If it could not be moved there.
    """
    if sys.platform == "win32":
        _recycle_on_windows(path)
    else:
        from send2trash import send2trash
        send2trash(path)
