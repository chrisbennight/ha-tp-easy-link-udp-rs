"""The bundled tplink_easy_smart build for this processor and C library."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from sysconfig import get_config_var

# Such as x86_64-linux-musl or aarch64-linux-gnu.
_path = Path(__file__).parent / "lib" / f"{get_config_var('MULTIARCH')}.so"
_spec = spec_from_file_location("tplink_easy_smart", _path)
_library = module_from_spec(_spec)
_spec.loader.exec_module(_library)

CableResult = _library.CableResult
EasySmartError = _library.EasySmartError
LoginError = _library.LoginError
SwitchTimeoutError = _library.SwitchTimeoutError
UnconfirmedError = _library.UnconfirmedError
Snapshot = _library.Snapshot
Switch = _library.Switch
SwitchInfo = _library.SwitchInfo
discover = _library.discover
