"""Built-in field subsets exported to other hosts at manifest build time."""


_SPLIT_PANE = ('right_input', 'right_text', 'focus', 'split', 'right_box')

# (declaration folder, consuming folder, declaration class). Each consumer gets
# its own manifest copy, so it can still run without the original provider.
SHARED_FIELDS = {
    ('xshell', 'cmd', 'XshellOptions'): _SPLIT_PANE,
    ('xshell', 'powershell', 'XshellOptions'): _SPLIT_PANE,
    ('spark', 'ssms', 'ClusterOptions'): ('query_id',),
}
