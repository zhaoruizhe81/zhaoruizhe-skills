// 学生乙《茶小满奶茶商城》原型图说明文档
const { Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, ImageRun, Table, TableRow, TableCell, WidthType, BorderStyle, ShadingType, Footer, PageNumber, NumberFormat } = require('docx');
const fs = require('node:fs');
const path = require('node:path');
const { parseArgs } = require('node:util');

const SONG = '宋体', HEI = '黑体';
const INK = '402421';

function body(text, opts = {}) {
  return new Paragraph({
    spacing: { line: 312 },
    indent: { firstLine: 480 },
    alignment: AlignmentType.JUSTIFIED,
    children: [new TextRun({ text, font: { ascii: SONG, eastAsia: SONG }, size: 24, color: '333333', ...opts.run })],
    ...opts.para,
  });
}
function h1(text, pageBreakBefore = false) {
  return new Paragraph({
    keepNext: true, pageBreakBefore,
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 280, after: 180, line: 312 },
    children: [new TextRun({ text, font: { ascii: HEI, eastAsia: HEI }, size: 32, bold: true, color: INK })],
  });
}
function h2(text, pageBreakBefore = false) {
  return new Paragraph({
    keepNext: true, pageBreakBefore,
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 240, after: 140, line: 312 },
    children: [new TextRun({ text, font: { ascii: HEI, eastAsia: HEI }, size: 28, bold: true, color: INK })],
  });
}
function caption(text) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 80, after: 160, line: 312 },
    children: [new TextRun({ text, font: { ascii: HEI, eastAsia: HEI }, size: 20, color: '666666' })],
  });
}
function img(dir, name, maxWidth = 600, maxHeight = 360) {
  const file = path.join(dir, `${name}.png`);
  const data = fs.readFileSync(file);
  if (data.length < 45 || data.toString('hex', 0, 16) !== '89504e470d0a1a0a0000000d49484452' ||
      data.toString('ascii', data.length - 8, data.length - 4) !== 'IEND') {
    throw new Error(`需要完整的 PNG 配图 ${file}`);
  }
  const width = data.readUInt32BE(16), height = data.readUInt32BE(20);
  if (!width || !height) throw new Error(`图片尺寸无效 ${file}`);
  const scale = Math.min(maxWidth / width, maxHeight / height);
  return new Paragraph({
    keepNext: true,
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 40 },
    children: [new ImageRun({ type: 'png', data, transformation: { width: width * scale, height: height * scale } })],
  });
}
const cellMargins = { top: 60, bottom: 60, left: 120, right: 120 };
function noteTable(rows) {
  const border = { style: BorderStyle.SINGLE, size: 4, color: 'C9B8A3' };
  const mk = (t, isHead, w) => new TableCell({
    width: { size: w, type: WidthType.DXA },
    borders: { top: border, bottom: border, left: border, right: border },
    shading: isHead ? { type: ShadingType.CLEAR, fill: 'F1E7DC' } : undefined,
    children: [new Paragraph({
      spacing: { line: 276 },
      alignment: AlignmentType.LEFT,
      children: [new TextRun({ text: t, font: { ascii: HEI, eastAsia: HEI }, size: 21, bold: !!isHead, color: isHead ? INK : '444444' })],
    })],
  });
  return new Table({
    width: { size: 9000, type: WidthType.DXA }, columnWidths: [1620, 2340, 5040], margins: cellMargins,
    rows: rows.map((r, i) => new TableRow({
      tableHeader: i === 0,
      cantSplit: true,
      children: [mk(r[0], i === 0, 1620), mk(r[1], i === 0, 2340), mk(r[2], i === 0, 5040)],
    })),
  });
}
const shot = (dir, name) => img(dir, `page_${name}`, 290, 420);

const content = (dir, student, className) => [
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 60 },
    children: [new TextRun({ text: '《茶小满奶茶商城》原型图说明文档', font: { ascii: HEI, eastAsia: HEI }, size: 44, bold: true, color: INK })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 120 },
    children: [new TextRun({ text: `班级：${className}    姓名：${student}    课程：Axure原型设计`, font: { ascii: SONG, eastAsia: SONG }, size: 24, color: '555555' })],
  }),
  body('《茶小满奶茶商城》原型包含注册登录、首页、商品详情、购物车和我的五个页面。本文档说明用户如何浏览商品、选购和结算，并列出各页的主要操作。'),

  h1('一、业务流程和产品架构'),
  h2('1.1 业务流程图'),
  img(dir, 'flow'),
  caption('图1-1 业务流程图'),
  body('用户可以先浏览商品、选择规格并加入购物车。未登录时，点击“去结算”会打开登录页。完成身份验证后，用户可从购物车继续结算，核对配送地址、商品规格与金额，再提交订单并付款。'),
  h2('1.2 功能架构图', true),
  img(dir, 'arch'),
  caption('图1-2 功能架构图'),
  body('首页提供搜索和推荐，商品详情页展示可选规格与用户评价。用户在购物车勾选商品、修改数量并使用优惠券。登录页支持密码、验证码和第三方登录。“我的”集中提供订单、收货地址和客服入口。'),
  h2('1.3 线框流程图'),
  img(dir, 'wireflow'),
  caption('图1-3 线框流程图（页面跳转关系）'),
  body('点击首页的商品卡片进入详情页，再点击“加入购物车”查看选购清单。图中展示了未登录用户点击“去结算”后的跳转过程。登录成功后进入“我的”，可通过底部导航返回首页或购物车。'),

  h1('二、原型说明', true),
  h2('2.1 注册登录页'),
  shot(dir, 'login'),
  caption('图2-1 注册登录页原型'),
  body('注册登录页是用户身份验证的唯一入口，页面顶部展示品牌 Logo 与欢迎语，中部为手机号与密码两个输入框，底部提供验证码登录、忘记密码及第三方登录（微信）等辅助登录方式。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['登录按钮', '点击', '校验手机号与密码非空后跳转到我的页'],
    ['验证码登录', '点击', '切换为短信验证码登录形态'],
    ['忘记密码', '点击', '进入找回密码流程提示'],
    ['返回热区', '点击', '返回来源页（首页或购物车）'],
  ]),
  h2('2.2 首页', true),
  shot(dir, 'home'),
  caption('图2-2 首页原型'),
  body('首页顶部设有搜索栏，可按奶茶、小料和门店检索。新人券包提示条下方的轮播图展示活动和配送时效。“今日推荐”以双列卡片展示商品图片、名称、价格与销量。底部导航可切换至购物车和“我的”。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['搜索栏/搜索按钮', '点击', '激活搜索状态，按关键词过滤商品'],
    ['登录入口', '点击', '跳转注册登录页，领取新人券包'],
    ['商品卡片', '点击', '跳转对应商品详情页'],
    ['底部导航', '点击', '首页、购物车、我的三个页签互相切换'],
  ]),
  h2('2.3 商品详情页', true),
  shot(dir, 'detail'),
  caption('图2-3 商品详情页原型'),
  body('商品详情页由商品主图、价格与已售信息、规格选择、用户评价与底部操作栏组成。底部操作栏提供加入购物车与立即购买两个转化出口，评价区展示买家评价与好评率，增强决策信任。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['规格选择', '点击', '在中杯/大杯、糖度冰量之间切换选中态'],
    ['加入购物车', '点击', '按当前选中规格将商品写入购物车'],
    ['立即购买', '点击', '携带当前规格直接进入结算流程'],
    ['返回热区', '点击', '返回首页列表'],
  ]),
  h2('2.4 购物车页', true),
  shot(dir, 'cart'),
  caption('图2-4 购物车页原型'),
  body('购物车页展示收货地址、店铺信息与商品列表。用户可以勾选商品并增减数量，结算栏随之更新合计金额。优惠券和凑单提示帮助用户查看可用优惠及距离免配送费还差的金额。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['商品勾选框', '点击', '切换选中态，合计金额联动更新'],
    ['数量步进器', '点击 + / −', '增减数量，小计与合计自动重算'],
    ['优惠券行', '点击', '展示可用优惠券与满减条件'],
    ['去结算按钮', '点击', '已登录直接结算，未登录跳转登录页'],
  ]),
  h2('2.5 我的页', true),
  shot(dir, 'mine'),
  caption('图2-5 我的页原型'),
  body('我的页是用户个人中心，展示头像与会员信息、订单状态入口（待付款、待发货、待收货、待评价）、收货地址、客服与退出登录等功能行，是订单履约与售后服务的统一入口。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['订单入口', '点击', '查看全部订单及各状态订单列表'],
    ['收货地址行', '点击', '管理收货地址簿'],
    ['联系客服行', '点击', '唤起客服会话入口'],
    ['退出登录行', '点击', '清除登录态并返回首页'],
  ]),

  h1('三、制作说明'),
  body('原型使用 Axure RP 制作。页面通过热区与点击事件跳转，购物车用条件判断控制数量下限，金额随选购数量更新。各页沿用奶茶棕（#8A4B2F）和圆角卡片样式。'),
];

const buildDocument = children => new Document({
  styles: { default: { document: { run: { font: { ascii: SONG, eastAsia: SONG }, size: 24 } } } },
  sections: [{
    properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 }, pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } } },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [new TextRun({ children: [PageNumber.CURRENT], font: { ascii: SONG, eastAsia: SONG }, size: 18, color: '888888' })],
        })],
      }),
    },
    children,
  }],
});

async function main() {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: {
    name: { type: 'string', default: '学生乙' }, class: { type: 'string', default: '________' },
    help: { type: 'boolean', short: 'h' },
  } });
  const usage = '用法 node generate_fy_doc.js [配图目录] [输出.docx] [--name 姓名] [--class 班级]';
  if (values.help) return console.log(usage);
  if (positionals.length > 2) throw new Error(usage);
  const [dir = '.', output = '学生乙_原型图说明文档.docx'] = positionals;
  const doc = buildDocument(content(dir, values.name, values.class));
  const buf = await Packer.toBuffer(doc);
  fs.mkdirSync(path.dirname(output), { recursive: true });
  fs.writeFileSync(output, buf, { flag: 'wx' });
  console.log('docx written', output, buf.length, 'bytes');
}

if (require.main === module) main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
