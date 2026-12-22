import pytest


def test_full_yaml_extracts_nodes_but_not_controller_or_rules():
    from gemini_checker.subscription import parse_subscription
    nodes = parse_subscription('''proxies:
  - {name: TW-01, type: ss, server: example.test, port: 443, cipher: aes-128-gcm, password: PRIVATE}
external-controller: 0.0.0.0:9090
rules: [MATCH,DIRECT]
''', '订阅1')
    assert len(nodes) == 1
    assert nodes[0].name == 'TW-01'
    assert nodes[0].source == '订阅1'
    assert nodes[0].config['password'] == 'PRIVATE'
    assert 'external-controller' not in nodes[0].config


def test_duplicate_names_get_distinct_identities_and_preserve_nodes():
    from gemini_checker.subscription import parse_subscription
    nodes = parse_subscription('proxies:\n- {name: TW, type: ss, server: a, port: 1}\n- {name: TW, type: ss, server: b, port: 2}', 'S1')
    assert len(nodes) == 2
    assert nodes[0].node_id != nodes[1].node_id
    assert nodes[0].config['server'] == 'a'
    assert nodes[1].config['server'] == 'b'


def test_metadata_entries_are_skipped_without_hiding_real_traffic_named_nodes():
    from gemini_checker.subscription import parse_subscription
    nodes = parse_subscription('proxies:\n- {name: 剩余流量：12GB, type: ss, server: a, port: 1}\n- {name: 套餐到期：长期有效, type: ss, server: b, port: 2}\n- {name: High-Traffic-TW, type: ss, server: c, port: 3}', 'S1')
    assert [n.name for n in nodes] == ['High-Traffic-TW']


@pytest.mark.parametrize('text', ['ss://not-yaml', 'proxy-providers: {}', 'proxies: nope', 'proxies: [123]', 'proxies:\n- {name: bad, type: ss, server: a, port: 99999}', '!!python/object/apply:os.system [echo SHOULD_NOT_RUN]'])
def test_unsupported_or_invalid_subscription_has_safe_error(text):
    from gemini_checker.subscription import parse_subscription, SubscriptionError
    with pytest.raises(SubscriptionError):
        parse_subscription(text, 'S1')


def test_filter_is_applied_to_original_display_names():
    from gemini_checker.subscription import parse_subscription, filter_nodes
    nodes = parse_subscription('proxies:\n- {name: TW-01, type: ss, server: a, port: 1}\n- {name: 香港, type: ss, server: b, port: 2}', 'S1')
    assert [n.name for n in filter_nodes(nodes, 'tw|台湾')] == ['TW-01']
    with pytest.raises(ValueError):
        filter_nodes(nodes, '[')


def test_download_subscription_uses_standard_clash_meta_user_agent(monkeypatch):
    from gemini_checker import subscription
    from gemini_checker.network import Response

    captured = {}

    def fake_fetch(url, proxy="", **kwargs):
        captured["url"] = url
        captured["headers"] = kwargs.get("headers")
        return Response(200, url, b"proxies: []")

    monkeypatch.setattr(subscription, "fetch", fake_fetch)
    body = subscription.download_subscription("https://example.test/sub")
    assert body == "proxies: []"
    assert captured["headers"] == {"User-Agent": subscription.SUBSCRIPTION_USER_AGENT}
    assert subscription.SUBSCRIPTION_USER_AGENT == "clash.meta/1.18.0"
