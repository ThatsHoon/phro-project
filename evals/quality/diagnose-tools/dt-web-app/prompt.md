---
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Edit, Write, Skill]
---

/phro-project:diagnose-tools app 폴더 프로젝트에 붙은 AI 도구를 진단해줘. 설정 폴더는 claude-config야. 제안까지만 하고 아직 적용하지는 마. tools.py는 내가 이미 돌려 놨어: 출력은 app/.phro-project/tools/tools-output.txt, 목록은 app/.phro-project/tools/inventory.json. 다시 돌리지 말고 그걸로 해.
