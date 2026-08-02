---
name: fetch-user-data-from-api
description: Auto-generated from: fetch user data from API, analyze, and generate a report
category: general
version: 1.0.0
---

# fetch-user-data-from-api

## Overview
Multi-step tool chain (3 calls) completed successfully.

## Steps
1. Call `api_call(url=/users)`
   → Expect result: [{"id":1,"name":"Alice"}]
2. Call `data_table(action=pivot)`
   → Expect result: table created
3. Call `chart_gen(type=html_bar)`
   → Expect result: chart rendered
