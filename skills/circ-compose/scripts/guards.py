"""Validation shared by the design builder, native checks and doctor."""

from contextlib import contextmanager
import hashlib
from importlib import metadata
from pathlib import Path
import re
import subprocess


TOOLKIT_COMMIT = '552b36f1b0ce5925955c9e80791be1c1a5bde582'
JAR_SHA256 = '43153587a2cacd6cb6e70b57804b9f3d3d0ab08b0b86b2a7abd091712e0c9737'
RESERVED = {'true', 'false', 'and', 'or', 'xor', 'not'}
# A driven high-impedance output is valid. These describe topology, not values.
WIRING_FAULTS = {'floating-input', 'dangling-wire', 'merged-junction', 'unlabeled-tunnel'}


def check_logic_inputs(names):
    for name in names:
        if name.lower() in RESERVED:
            raise ValueError(f'logic input {name!r} is a reserved expression word')


def check_findings(findings):
    errors = [str(i) for i in findings if i.severity == 'error' or i.code in WIRING_FAULTS]
    if errors:
        raise ValueError('electrical or structural faults:\n' + '\n'.join(errors))


@contextmanager
def pin_label_geometry(project):
    """Expose Logisim 3.9.0 Pin.pinLabelLoc to toolkit geometry, only in memory."""
    opposite = {'east': 'west', 'west': 'east', 'north': 'south', 'south': 'north'}
    changed = []
    try:
        for circuit in project.circuits:
            for pin in circuit.find('Pin'):
                if project.lib_desc(pin) != '#Wiring':
                    continue
                # PinAttributes omits labelloc, even when a builder wrote one.
                side = opposite.get(pin.get('facing', 'east'))
                if side and pin.get('labelloc', 'west') != side:
                    changed.append((pin, pin.get('labelloc')))
                    pin.set('labelloc', side)
        yield
    finally:
        for pin, previous in changed:
            if previous is None:
                pin.attrs.pop('labelloc')
            else:
                pin.set('labelloc', previous)


def _toolkit_version(root):
    # Never pick up a different installation earlier on the metadata search path.
    for dist in metadata.distributions(path=[str(root)], name='logisim-toolkit'):
        return dist.version
    try:
        import tomllib
        with (root / 'pyproject.toml').open('rb') as source:
            project = tomllib.load(source).get('project', {})
        if isinstance(project, dict) and project.get('name') == 'logisim-toolkit':
            return project.get('version')
    except (ImportError, OSError, ValueError):
        pass  # Python 3.10 source checkouts still report the Git revision.
    return None


def _revision(package):
    root = package.parent
    if not (root / '.git').exists():
        return None, None

    def git(*args):
        return subprocess.run(['git', '-C', root, *args], capture_output=True, text=True,
                              check=True, timeout=10).stdout.strip()

    try:
        git('ls-files', '--error-unmatch', '--', f'{package.name}/io.py')
        commit = git('rev-parse', '--verify', 'HEAD')
        dirty = bool(git('status', '--porcelain', '--', package.name, 'pyproject.toml'))
        return commit, dirty
    except (OSError, subprocess.SubprocessError):
        return None, None


def _version(executable):
    result = subprocess.run([executable, '-version'], text=True, capture_output=True,
                            check=True, timeout=15)
    match = re.search(r'(?:version "|javac )((\d+)[^\s"]*)', result.stdout + result.stderr)
    return (match[1], int(match[2])) if match else (None, None)


def dependencies(env):
    """Report evidence for the paths selected by tools(), including non-Git installs."""
    package = Path(env['toolkit']).resolve()
    commit, dirty = _revision(package)
    toolkit_status = 'unknown'
    if commit:
        toolkit_status = 'match' if commit == TOOLKIT_COMMIT and not dirty else 'mismatch'
    digest = hashlib.sha256()
    with Path(env['jar']).open('rb') as jar:
        while block := jar.read(1024 * 1024):
            digest.update(block)
    checksum = digest.hexdigest()
    java = Path(env['java'])
    runtime, java_major = _version(java)
    compiler, javac_major = _version(java.with_name('javac' + java.suffix))
    majors = (java_major, javac_major)
    jdk_status = 'unknown' if None in majors else 'match'
    if any(m is not None and m < 21 for m in majors):
        jdk_status = 'mismatch'
    return {
        'toolkit_version': _toolkit_version(package.parent),
        'toolkit_commit': commit, 'toolkit_dirty': dirty, 'toolkit_status': toolkit_status,
        'jar_sha256': checksum, 'jar_status': 'match' if checksum == JAR_SHA256 else 'mismatch',
        'java_version': runtime, 'javac_version': compiler, 'jdk_status': jdk_status,
    }
