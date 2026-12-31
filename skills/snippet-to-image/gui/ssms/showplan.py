"""Import display-only SQL Server ShowPlan XML or a JSON operator tree from memory."""
import json
import re
import sys
import xml.etree.ElementTree as ET


_MAX_CHARS = 4 * 1024 * 1024
_MAX_NODES = 256
_MAX_DEPTH = 32
_NODE_FIELDS = {'id', 'operator', 'logical', 'object', 'cost', 'rows', 'details', 'children'}


def _text(value, key, limit, *, required=False):
    if not isinstance(value, str) or len(value) > limit or re.search(r'[\x00\ud800-\udfff]', value):
        raise ValueError(f'ShowPlan {key} requires a string of at most {limit} characters')
    if required and (not value.strip() or not value.isprintable()):
        raise ValueError(f'ShowPlan {key} requires a nonempty name')
    return value.strip() if required else value


def _number(value, key, maximum=sys.float_info.max):
    if value is not None and (type(value) not in (int, float) or not 0 <= value <= maximum):
        raise ValueError(f'ShowPlan {key} must be a finite number between 0 and {maximum}')
    return value


def validate_plan(plan: dict) -> dict:
    """Normalize a plan or bare operator without modifying the caller's tree."""
    if isinstance(plan, dict) and 'operator' in plan and 'root' not in plan:
        plan = {'root': plan}
    if not isinstance(plan, dict) or 'root' not in plan or plan.keys() - {'sql', 'cost', 'root'}:
        raise ValueError('ShowPlan requires a root operator and optional sql and cost fields')
    sql = _text(plan.get('sql', ''), 'sql', 262144)
    cost = _number(plan.get('cost'), 'statement cost', 100)
    used = set()
    pending = []

    def visit(item, depth):
        if depth > _MAX_DEPTH or len(used) + len(pending) >= _MAX_NODES:
            raise ValueError(f'ShowPlan supports at most {_MAX_NODES} nodes and {_MAX_DEPTH} levels')
        if not isinstance(item, dict) or item.keys() - _NODE_FIELDS:
            raise ValueError('ShowPlan expected an operator object with known fields')
        children = item.get('children', [])
        if not isinstance(children, list):
            raise ValueError('ShowPlan children must be an array')
        node = dict(operator=_text(item.get('operator'), 'operator', 256, required=True),
                    logical=_text(item.get('logical', ''), 'logical', 256),
                    object=_text(item.get('object', ''), 'object', 4096),
                    details=_text(item.get('details', ''), 'details', 16384),
                    cost=_number(item.get('cost'), 'operator cost', 100),
                    rows=_number(item.get('rows'), 'rows'))
        if 'id' in item:
            key = item['id']
            if type(key) is int and 0 <= key < 10**128:
                key = str(key)
            key = _text(key, 'id', 128, required=True)
            if key in used:
                raise ValueError(f'ShowPlan duplicate operator id {key}')
            used.add(key)
            node['id'] = key
        else:
            pending.append(node)
        node['children'] = [visit(child, depth + 1) for child in children]
        return node

    root = visit(plan['root'], 1)
    # Reserve explicit IDs throughout the plan before numbering unnamed operators.
    available = (str(i) for i in range(_MAX_NODES) if str(i) not in used)
    for node in pending:
        node['id'] = next(available)
    return dict(sql=sql, cost=cost, root=root)


class _PlanBuilder(ET.TreeBuilder):
    """Bound the full XML document, including metadata and unselected statements."""

    def __init__(self):
        super().__init__()
        self.depth = self.count = 0

    def doctype(self, name, pubid, system):
        raise ValueError('ShowPlan XML must not contain a DTD or entity declarations')

    def start(self, tag, attrs):
        self.count += 1
        self.depth += 1
        if self.depth > 128 or self.count > 50000:
            raise ValueError('ShowPlan XML exceeds 128 levels or 50000 elements')
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def _estimate(element, key):
    raw = element.get(key)
    if raw is None:
        return None
    if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', raw.strip()):
        raise ValueError(f'ShowPlan invalid {key}')
    return _number(float(raw), key)


def _sum(costs):
    if None not in costs:
        return _number(sum(costs), 'total cost')


def _percent(cost, total):
    if cost is not None and total:
        # SQL Server serializes rounded estimates, sometimes just outside the range.
        return min(100.0, max(0.0, cost / total * 100))


def _parts(element):
    # RelOp wrappers differ by operator. Stop at each input so its objects and
    # scalar expressions cannot leak into the parent operator's description.
    for part in element:
        yield part
        if part.tag not in ('RelOp', 'QueryPlan'):
            yield from _parts(part)


def _operator(element, total):
    children, costs, objects, expressions = [], [], [], []
    for part in _parts(element):
        if part.tag == 'RelOp':
            children.append(_operator(part, total))
            costs.append(_estimate(part, 'EstimatedTotalSubtreeCost'))
        elif part.tag == 'Object':
            keys = ('Server', 'Database', 'Schema', 'Table', 'Index')
            name = '.'.join(part.get(k) for k in keys if part.get(k))
            if name:
                objects.append(name)
        elif part.tag == 'ScalarOperator' and part.get('ScalarString'):
            expressions.append(part.get('ScalarString'))

    subtree = _estimate(element, 'EstimatedTotalSubtreeCost')
    inputs = _sum(costs)
    direct = _sum([_estimate(element, 'EstimateCPU'), _estimate(element, 'EstimateIO')])
    own = subtree - inputs if subtree is not None and inputs is not None else direct
    node = dict(operator=element.get('PhysicalOp'), logical=element.get('LogicalOp', ''),
                object=', '.join(dict.fromkeys(objects)), details='\n'.join(dict.fromkeys(expressions)),
                cost=_percent(own, total), rows=_estimate(element, 'EstimateRows'), children=children)
    if 'NodeId' in element.attrib:
        node['id'] = element.get('NodeId')
    return node


def _statements(batch):
    for stmt in batch.iter():
        if not stmt.tag.startswith('Stmt'):
            continue
        path = 'Condition/QueryPlan/RelOp' if stmt.tag == 'StmtCond' else 'QueryPlan/RelOp'
        roots = stmt.findall(path)
        if len(roots) > 1:
            raise ValueError('ShowPlan expected a single root RelOp per query plan')
        if roots:
            rel = roots[0]
            total = _estimate(stmt, 'StatementSubTreeCost')
            if total is None:
                total = _estimate(rel, 'EstimatedTotalSubtreeCost')
            yield stmt, rel, total


def _xml(raw, statement):
    try:
        doc = ET.fromstring(raw, parser=ET.XMLParser(target=_PlanBuilder()))
    except ET.ParseError as exc:
        raise ValueError(f'ShowPlan invalid XML: {exc}') from None
    namespace, _, name = doc.tag.rpartition('}')
    if name != 'ShowPlanXML':
        raise ValueError('ShowPlan expected a ShowPlanXML document')
    if namespace:
        prefix = namespace + '}'
        for element in doc.iter():
            element.tag = element.tag.removeprefix(prefix)

    # Selection is in document order. Only the containing batch contributes to
    # the statement percentage, even when StatementId restarts in another batch.
    for batch in doc.findall('BatchSequence/Batch') or [doc]:
        plans = list(_statements(batch))
        if statement > len(plans):
            statement -= len(plans)
            continue
        stmt, rel, total = plans[statement - 1]
        if sum(1 for _ in rel.iter('RelOp')) >= _MAX_NODES:
            raise ValueError(f'ShowPlan supports at most {_MAX_NODES} nodes including the statement')
        cost = _percent(total, _sum([item[2] for item in plans]))
        sql = stmt.get('StatementText', '')
        verb = re.match(r'\s*(SELECT|INSERT|UPDATE|DELETE|MERGE)\b', sql, re.I)
        root = dict(id='statement', operator=stmt.get('StatementType', verb[1].upper() if verb else 'Statement'),
                    rows=_estimate(stmt, 'StatementEstRows'), children=[_operator(rel, total)])
        return validate_plan(dict(sql=sql, cost=cost, root=root))
    raise ValueError('ShowPlan statement out of range or no statement with a query plan')


def _json_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate field in JSON object')
    return obj


def parse_showplan(raw: str, statement: int = 1) -> dict:
    """Select a one-based query plan from decoded XML, or load a single JSON tree."""
    if type(statement) is not int or statement < 1:
        raise ValueError('ShowPlan statement must be a positive integer starting at 1')
    if not isinstance(raw, str) or len(raw) > _MAX_CHARS or '\x00' in raw:
        raise ValueError(f'ShowPlan requires decoded text of at most {_MAX_CHARS} characters')
    raw = raw.lstrip('\ufeff \r\n\t')
    if raw.startswith('<'):
        return _xml(raw, statement)
    if statement != 1:
        raise ValueError('ShowPlan JSON contains only one statement')
    try:
        plan = json.loads(raw, object_pairs_hook=_json_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'ShowPlan invalid JSON: {exc}') from None
    return validate_plan(plan)
