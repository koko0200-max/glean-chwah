
def step_a():
    return step_b()

def step_b():
    return step_c()

def step_c():
    return 42

def entry():
    return step_a()
