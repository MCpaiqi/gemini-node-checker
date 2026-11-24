import pytest


@pytest.mark.parametrize(('body', 'expected'), [
    ('<title>Google Gemini</title><script>x=[0,2,1,200,"TWN"]</script>', ('candidate', 'TWN')),
    ('<title>Google Gemini</title><script>x=[0, 2, 1, 200, "CHN"]</script>', ('chn', 'CHN')),
    ('<title>Google Gemini</title><script>x=[0,2,1,200,"USA"]</script>', ('candidate', 'USA')),
    ('<title>Google Gemini</title>No marker here', ('unknown', '')),
    ('<title>Google Gemini</title>,2,1,200,"TWN"; ,2,1,200,"CHN"', ('unknown', '')),
    ('<title>Google Gemini</title>,2,1,200,&quot;TWN&quot;', ('candidate', 'TWN')),
])
def test_region_classification_is_conservative(body, expected):
    from gemini_checker.detection import classify_page
    result = classify_page(200, 'https://gemini.google.com/app', body)
    assert (result.status, result.region) == expected
    assert result.conversation_verified is False


def test_http_200_without_marker_is_not_reported_as_usable():
    from gemini_checker.detection import classify_page
    result = classify_page(200, 'https://gemini.google.com/app', '<title>Google Gemini</title>45631641,null,true')
    assert result.status == 'unknown'


@pytest.mark.parametrize(('status', 'url', 'body'), [
    (403, 'https://gemini.google.com/app', ',2,1,200,"TWN"'),
    (200, 'https://accounts.google.com/login', ',2,1,200,"TWN"'),
    (200, 'https://consent.google.com/', ',2,1,200,"TWN"'),
    (200, 'https://gemini.google.com/sorry/', 'unusual traffic ,2,1,200,"TWN"'),
])
def test_challenge_or_http_error_does_not_become_candidate(status, url, body):
    from gemini_checker.detection import classify_page
    assert classify_page(status, url, body).status == 'page_error'
