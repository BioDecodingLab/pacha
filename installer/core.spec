# PyInstaller's recipe for the packed core: `python -m pacha.local_api` as one folder that runs
# without Python, which the installer carries beside the window (D-1050).
#
# scripts/installer.sh runs this file with the PyInstaller of the dependency group «installer»,
# in an environment that holds the core's packages and nothing else. The folder `core/` that it
# writes holds the program `pacha-core` and its libraries. The window starts that program with
# the data folder in PACHA_DATA_DIR and the launch key on its standard input, exactly as it
# would start `python -m pacha.local_api` (S9 of D-1061). PyInstaller itself defines the names
# Analysis, PYZ, EXE, COLLECT and SPECPATH before it runs a recipe.

from pathlib import Path

REPOSITORY = Path(SPECPATH).parent

# The installer carries ONNX Runtime only. PyTorch, torchvision and the ONNX exporter arrive
# with the signed training pack on computers that train, so the core never packs them, even
# where a developer's environment holds them (C49 of D-1075, S5 of D-1061).
TRAINING_PACK = ["torch", "torchvision", "onnx", "onnxscript"]
# PyInstaller needs setuptools in the build environment, and its hook would pack setuptools with
# the copies of other packages that setuptools carries inside it. The core imports none of them,
# and no licence check reads those copies, since none is a package of its own (TC-2).
BUILD_TOOLS = ["setuptools", "pkg_resources", "_distutils_hack"]

analysis = Analysis(
    [str(REPOSITORY / "src" / "pacha" / "local_api" / "__main__.py")],
    pathex=[str(REPOSITORY / "src")],
    excludes=TRAINING_PACK + BUILD_TOOLS,
    # uvicorn picks its HTTP and WebSocket protocols by name when it starts, so no import
    # statement names them; the core asks for the sans-I/O WebSocket of websockets.
    hiddenimports=["uvicorn.protocols.websockets.websockets_sansio_impl"],
    # An export validates each package against the copy of Camtrap DP 1.0.2 that sits in this
    # folder of JSON files, which no import statement names, so the recipe packs it as data
    # beside the module that reads it (QA-7, C17 of D-1066).
    datas=[
        (
            str(REPOSITORY / "src" / "pacha" / "publication" / "camtrap_dp_1_0_2"),
            "pacha/publication/camtrap_dp_1_0_2",
        )
    ],
    noarchive=False,
)
archive = PYZ(analysis.pure)
program = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="pacha-core",
    # The window talks to the core over its standard input and output, which only a console
    # program keeps on Windows; the window hides the console that Windows would open.
    console=True,
    # UPX would compress the libraries, and some virus scanners flag programs packed that way.
    upx=False,
)
COLLECT(program, analysis.binaries, analysis.datas, name="core", upx=False)
