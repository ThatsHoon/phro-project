---
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Edit, Write, Skill]
---

/phro-project:diagnose-tools app 프로젝트 진단해줘. 설정 폴더는 claude-config야. 세션마다 토큰이 얼마나 새는지 숫자로 알려줘. tools.py는 내가 이미 돌려 놨어: 출력은 app/.phro-project/tools/tools-output.txt, 목록은 app/.phro-project/tools/inventory.json. 다시 돌리지 말고 그걸로 해.
