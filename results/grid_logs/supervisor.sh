#!/bin/bash
# run_window_grid.py가 원인 불명으로(OS 절전/재부팅/크래시 로그 없음 — 아마
# Claude Code 하네스의 백그라운드 작업 최대 실행시간 제한으로 추정) 몇 시간마다
# 죽는 걸 관찰해서 만든 감시 루프. build_events.py 쪽 종목 단위 체크포인트와
# 별개로, "9개 조합 전체가 끝날 때까지 죽으면 그냥 다시 켠다"만 담당한다.
cd "C:/Users/SAMSUNG/2trading"
PY="/c/Users/SAMSUNG/miniconda3/envs/trading/python.exe"

while true; do
  "$PY" run_window_grid.py --status | grep -q "남음 0개"
  if [ $? -eq 0 ]; then
    echo "[supervisor] 전체 완료 확인. 종료."
    break
  fi
  echo "[supervisor] $(date '+%Y-%m-%d %H:%M:%S') run_window_grid.py 시작"
  "$PY" run_window_grid.py
  echo "[supervisor] $(date '+%Y-%m-%d %H:%M:%S') 종료(exit=$?). 5초 후 상태 재확인."
  sleep 5
done
