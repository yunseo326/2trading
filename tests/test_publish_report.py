from publish_report import DAILY_SLUG, render_index


def test_render_index_features_daily_dashboard_and_groups_reports():
    entries = [
        {
            "slug": "sp500-screener",
            "title": "SP500 스크리너",
            "description": "채널 이탈 종목",
            "updated": "2026-08-25",
        },
        {
            "slug": DAILY_SLUG,
            "title": "Best5 일일 매매 대시보드",
            "description": "매일 갱신",
            "updated": "2026-09-02",
        },
    ]

    html = render_index(entries)

    assert "매일 자동 갱신" in html
    assert "오늘의 대시보드 열기" in html
    assert "추세 채널 연구" in html
    assert html.count(f'reports/{DAILY_SLUG}.html') == 1


def test_render_index_escapes_manifest_content():
    html = render_index(
        [
            {
                "slug": "new-report",
                "title": "<새 연구>",
                "description": "A & B",
                "updated": "2026-09-02",
            }
        ]
    )

    assert "&lt;새 연구&gt;" in html
    assert "A &amp; B" in html
    assert "<새 연구>" not in html
