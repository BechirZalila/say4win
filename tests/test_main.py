import subprocess
import sys

import pytest

from say4win import __version__
from say4win.__main__ import main


def test_version_en_processus(capsys):
    with pytest.raises(SystemExit) as fin:
        main(["--version"])
    assert fin.value.code == 0
    assert capsys.readouterr().out.strip() == f"say4win {__version__}"


def test_version_par_python_m():
    resultat = subprocess.run(
        [sys.executable, "-m", "say4win", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert resultat.stdout.strip() == f"say4win {__version__}"


def test_sans_argument_termine_proprement():
    assert main([]) == 0
