
def helper():
    return 1

def worker():
    return helper()

def entry():
    return worker()
