"""Story 11.7, D1: pull request numbers in commit messages get their repository.

Only a number that means a pull request is changed. "node #0", "block #1" and
"Decision #2" stay as they are. Run directly, it prints every changed line that
is no merge line, and how many merge lines there are.
"""
import re, subprocess, sys

PR = re.compile(rb"""
    (?P<model>moonblokz-model\ \(?(?:PR\ )?)\#(?P<m>\d+)\b      # names the other repository
  | (?P<own>Merge\ pull\ request\ |\bPRs?\ |re-land(?:ing)?\ (?:of\ )?|\(follow-up\ to\ |(?<=\#41)\xe2\x80\x93)\#(?P<o>\d+)\b
  | \((?P<p>\#(?P<q>\d+))(?=\)|\ follow-up)                      # (#12), (#26 follow-up)
""", re.X)


def rewrite(message, repo):
    def one(m):
        if m['m']:
            before = m['model'] if b'(' in m['model'] else b''  # "of moonblokz-model (#4)"
            return before + b'petersallai/moonblokz-model#' + m['m']
        name = b'petersallai/' + repo
        if m['o']:
            return m['own'] + name + b'#' + m['o']
        return b'(' + name + b'#' + m['q']
    return PR.sub(one, message)


if __name__ == '__main__':
    for r in sys.argv[1:]:
        t = subprocess.run(['git', '-C', '/Users/slp/moonblokz/' + r, 'log', 'main', '--format=%B'],
                           capture_output=True).stdout
        merges = 0
        for line in t.split(b'\n'):
            new = rewrite(line, r.encode())
            if new != line:
                if line.startswith(b'Merge pull request #'):
                    merges += 1
                else:
                    print(r, '|', line.decode(), '\n    ->', new.decode())
        print('--', r, merges, 'merge lines')
