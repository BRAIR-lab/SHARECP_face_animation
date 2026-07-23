# Copyright 2026 Enrico Donato
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The standard ament linters: licence headers, code style, docstrings."""

from ament_copyright.main import main as copyright_main
from ament_flake8.main import main_with_errors as flake8_main
from ament_pep257.main import main as pep257_main
import pytest

PATHS = ['.', 'test']


@pytest.mark.copyright
@pytest.mark.linter
def test_copyright():
    """Every source file must carry the Apache licence header."""
    assert copyright_main(argv=PATHS) == 0, 'Found errors'


@pytest.mark.flake8
@pytest.mark.linter
def test_flake8():
    """Style and obvious-error check."""
    rc, errors = flake8_main(argv=[])
    assert rc == 0, (
        'Found %d code style errors / warnings:\n' % len(errors)
        + '\n'.join(errors)
    )


@pytest.mark.linter
@pytest.mark.pep257
def test_pep257():
    """Docstring convention check.

    Uses the ament convention, minus D213. D213 wants the summary on the second
    line, which is mutually exclusive with D212 (summary on the first line);
    this project writes first-line summaries throughout, so D213 is opted out of
    rather than being silently violated.
    """
    argv = PATHS + ['--convention', 'ament', '--add-ignore', 'D213']
    assert pep257_main(argv=argv) == 0, 'Found code style errors / warnings'
