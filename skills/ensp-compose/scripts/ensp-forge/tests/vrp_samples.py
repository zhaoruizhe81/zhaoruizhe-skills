def display(check, body):
    return f'{check.command}\n{body}\n<{check.device}>'


def ping_output(device, target, received=5, source=None):
    opts = ('ipv6 ' if ':' in target else '') + '-c 5 ' + (f'-a {source} ' if source else '')
    return '\r\n'.join([
        f'ping {opts}{target}', f'  PING {target}: 56  data bytes, press CTRL_C to break',
        *['    Request time out' for _ in range(5 - received)],
        *[f'    Reply from {target}: bytes=56 Sequence={i} ttl=255 time=1 ms'
          for i in range(6 - received, 6)],
        '', f'  --- {target} ping statistics ---', '    5 packet(s) transmitted',
        f'    {received} packet(s) received', f'    {100 - received * 20}.00% packet loss',
        '', f'<{device}>'])
