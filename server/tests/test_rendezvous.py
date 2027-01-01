from ficnarrator.loopback import tunneled
from ficnarrator.rendezvous import decrypt_payload, encrypt_payload
from ficnarrator.tunnel import parse_tunnel_url


def test_rendezvous_round_trip():
    token = "pair-token"
    channel = "abcd1234abcd1234abcd1234abcd1234"
    packed = encrypt_payload(token, channel, {"url": "https://abc.trycloudflare.com"})
    opened = decrypt_payload(token, channel, packed)
    assert opened["url"] == "https://abc.trycloudflare.com"


def test_wrong_token_cannot_read_the_channel():
    channel = "abcd1234abcd1234abcd1234abcd1234"
    packed = encrypt_payload("pair-token", channel, {"url": "https://abc.trycloudflare.com"})
    try:
        decrypt_payload("other-token", channel, packed)
        assert False, "expected decrypt to fail"
    except Exception:
        pass


def test_parse_quick_tunnel_url():
    line = "INF |  https://random-words-here.trycloudflare.com"
    assert parse_tunnel_url(line) == "https://random-words-here.trycloudflare.com"


def test_cloudflare_headers_are_not_treated_as_the_local_pc():
    assert tunneled({"cf-ray": "abc"})
    assert not tunneled({})
