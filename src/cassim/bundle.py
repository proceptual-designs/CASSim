"""Which devices this build holds (decision 0032 item 8).

`tools.publish --bundle NAME` writes its own copy of this file into the build. This copy, the one
in the repo, lists every built device, so the tests and `flet run` behave as the all-in-one app.
"""

NAME = "all"
DEVICES = ("nspire", "pseudocode", "scientific", "classpad")
# Devices being built: in development `--app` opens one (it is then on Home too), and only the
# testing site's build lists them (`tools.publish`, source CASSim-calc), so no stable site
# ships them. Published bundle files have no PREVIEW. None now: the ClassPad joined DEVICES
# in 0.3.0.
PREVIEW: tuple[str, ...] = ()
SOURCE = "Development"
# The versions a build ships, for the About box: in the browser the UI worker has no package
# metadata for CASSim and no SymPy at all (it is in the engine worker). Empty here: the About box
# then reads the installed packages.
VERSIONS: dict[str, str] = {}
