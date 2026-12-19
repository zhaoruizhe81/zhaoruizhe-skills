import { editRecords, intern, pageIndex, runEdit } from '../src/repair/edit.mjs';
import { field } from './zee-rp/scripts/parse-payload.mjs';

const usage = '参数 <src> <dst> <页面名> <来源样式ID> <目标样式ID>';
runEdit(usage, (buffer, args) => {
  if (args.length !== 3) throw new Error(usage);
  const index = pageIndex(buffer, args[0]);
  return editRecords(buffer, r => r.index === index, (g, record) => {
    const [from, to] = args.slice(1).map(id => g.objects.get(Number(id)));
    if ([from, to].some(o => o?.className !== 'Axure:Style')) throw new Error('必须指定同一页面内的两个样式');
    const match = field(from.body, 'MatchInfo');
    if (match?.tag !== 1 || field(to.body, 'MatchInfo')) throw new Error('来源缺少 MatchInfo 或目标已含此字段');
    to.body.entries.push([intern(record, 'MatchInfo'), structuredClone(match)]);
    return true;
  });
});
