---
name: forage-code
description: code candidate
category: forage
version: 1.0.0
---

Foraged candidate skill derived from: Code Candidate
Source: https://gitee.com/x/y
Kind: code | Origin: gitee
Candidate reusable patterns: lineage

# code

```python
def foo():
    bar()

def bar():
    pass
```

## Code-context blast-radius (top impacted)
- `foo`: upstream=[], downstream=['bar']
- `bar`: upstream=['foo'], downstream=[]
