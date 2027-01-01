from ficnarrator.gpu import parse_driver


def test_parse_driver_reads_major_and_minor():
    assert parse_driver("570.65") == (570, 65)
    assert parse_driver("572.16") == (572, 16)
    assert parse_driver("570.65") >= (570, 65)
    assert parse_driver("566.36") < (570, 65)
