"""Read a finished demand packet. Only the compiler decides what goes in it."""
from pathlib import Path

def inputs(path):
    data = Path(path).read_bytes()
    assert data[:1] == b'\x01'
    i = 1

    def record():
        nonlocal i
        j = data.index(b':', i)
        end = j + 1 + int(data[i:j])
        assert data[end:end+1] == b','
        i = end + 1
        return data[j+1:end]

    goal, script = record(), record()
    assert goal and script
    files = {}
    while i < len(data):
        key = record().decode('ascii')
        assert key not in files
        files[key] = record()
    return files
