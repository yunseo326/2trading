"""이탈 이벤트 생성 패키지.

`artifact/sp500_screener.html`의 JS 이벤트 스캐너를 Python으로 옮긴 것.
브라우저에서만 돌던 이벤트 정의를 파이썬으로 가져와, 지표 결합·백테스트에
쓸 수 있는 이벤트 테이블로 만드는 것이 목적이다.
"""

from events.channel import (
    ChannelSeries,
    EVENT_CONFIGS,
    EventConfig,
    build_series_from_ohlcv,
    log_true_range,
    rolling_log_atr,
    scan_channel_events,
    window_average_atr,
)
from events.labels import EVENT_COLUMNS, label_events

__all__ = [
    "ChannelSeries",
    "EVENT_CONFIGS",
    "EVENT_COLUMNS",
    "EventConfig",
    "build_series_from_ohlcv",
    "label_events",
    "log_true_range",
    "rolling_log_atr",
    "scan_channel_events",
    "window_average_atr",
]
