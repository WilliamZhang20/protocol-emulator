"""Keep firmware's parameter targets and event polls aligned with PE placement."""


def rebind_functions(meta, mapping):
    def target(cell):
        dest = mapping.get(cell, cell)
        if dest is None:
            raise ValueError(f'host still uses eliminated timer {cell}')
        return dest

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if 'flag' in node:
                cell, bit = divmod(node['flag'], 4)
                node['flag'] = 4*target(cell) + bit
            if node.get('op') == 'param':
                node['cell'] = target(node['cell'])
            for item in node.values():
                visit(item)

    visit(meta.get('functions', {}))
