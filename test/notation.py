"""Check the source alphabet for files and generated fragments alike."""
import re


def check_notation(p, data):
    for i, row in enumerate(data.decode().splitlines(), 1):
        # Delimiters in quoted ASCII and comments belong to the source text.
        text = re.sub(r'"[^"]*"', '', row).partition('//')[0]
        code = text.replace('::', '').replace('=>', '').replace('<=', '')
        assert not re.search(r'[=:]|@\(|\w@\d', code), (p, i, row)
