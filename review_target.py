import os, pickle, subprocess
def load_data(path):
    with open(path,'rb') as f: return pickle.load(f)
def run_cmd(cmd): return subprocess.check_output(cmd, shell=True)
def get_env(key): return os.environ.get(key, 'NOT_SET')
def cache(fn):
    _cache={}
    def wrapper(*a):
        if a not in _cache: _cache[a]=fn(*a)
        return _cache[a]
    return wrapper