// 学生乙《茶小满奶茶商城》原型图说明文档
const { Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, ImageRun, Table, TableRow, TableCell, WidthType, BorderStyle, ShadingType, Footer, PageNumber, NumberFormat } = require('docx');
const fs = require('fs');

const SONG = '宋体', HEI = '黑体';
const INK = '402421', BRAND = '8A4B2F';

function body(text, opts = {}) {
  return new Paragraph({
    spacing: { line: 312 },
    indent: { firstLine: 480 },
    alignment: AlignmentType.JUSTIFIED,
    children: [new TextRun({ text, font: { ascii: SONG, eastAsia: SONG }, size: 24, color: '333333', ...opts.run })],
    ...opts.para,
  });
}
function h1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 280, after: 180, line: 312 },
    children: [new TextRun({ text, font: { ascii: HEI, eastAsia: HEI }, size: 32, bold: true, color: INK })],
  });
}
function h2(text) {
  return new Paragraph({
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
function img(path, wPx, hPx) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 40 },
    children: [new ImageRun({ type: 'png', data: fs.readFileSync(path), transformation: { width: wPx, height: hPx } })],
  });
}
const cellMargins = { top: 60, bottom: 60, left: 120, right: 120 };
function noteTable(rows) {
  const border = { style: BorderStyle.SINGLE, size: 4, color: 'C9B8A3' };
  const mk = (t, isHead, w) => new TableCell({
    width: { size: w, type: WidthType.PERCENTAGE },
    margins: cellMargins,
    shading: isHead ? { type: ShadingType.CLEAR, fill: 'F1E7DC' } : undefined,
    children: [new Paragraph({
      spacing: { line: 276 },
      alignment: AlignmentType.LEFT,
      children: [new TextRun({ text: t, font: { ascii: HEI, eastAsia: HEI }, size: 21, bold: !!isHead, color: isHead ? INK : '444444' })],
    })],
  });
  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    borders: { top: border, bottom: border, left: border, right: border, insideHorizontal: border, insideVertical: border },
    rows: rows.map((r, i) => new TableRow({
      tableHeader: i === 0,
      cantSplit: true,
      children: [mk(r[0], i === 0, 18), mk(r[1], i === 0, 26), mk(r[2], i === 0, 56)],
    })),
  });
}
const shotW = 290, shotH = Math.round(290 * 1048 / 864); // 页面截图统一比例

const children = [
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 60 },
    children: [new TextRun({ text: '《茶小满奶茶商城》原型图说明文档', font: { ascii: HEI, eastAsia: HEI }, size: 44, bold: true, color: INK })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 120 },
    children: [new TextRun({ text: '班级：你的班级    姓名：学生乙    课程：Axure原型设计', font: { ascii: SONG, eastAsia: SONG }, size: 24, color: '555555' })],
  }),
  body('本文档基于第四个项目《商城项目》的高保真原型（茶小满奶茶商城，Axure RP 格式，附件：学生乙_商城项目.rp），对整体业务流程、产品架构与各页面原型进行标记与说明。原型共包含 5 个页面：注册登录页、首页、商品详情页、购物车页与我的页，页面间通过热区与点击事件完成跳转闭环。'),

  h1('一、业务流程和产品架构'),
  h2('1.1 业务流程图'),
  img('/tmp/fy_doc/flow.png', 600, 215),
  caption('图1-1 业务流程图'),
  body('用户的核心下单链路为：浏览首页 → 查看商品详情 → 加入购物车 → 登录/注册 → 去结算 → 提交订单 → 支付 → 下单完成。未登录用户可以浏览商品与加入购物车，但在点击去结算时被引导至登录页完成身份验证，登录成功后返回购物车继续结算，保证业务闭环的同时降低浏览阶段的流失。'),
  h2('1.2 功能架构图'),
  img('/tmp/fy_doc/arch.png', 600, 254),
  caption('图1-2 功能架构图'),
  body('产品采用经典的移动端电商五页架构：首页承担流量分发（搜索、轮播 Banner、今日推荐）；登录页负责账号体系（手机号密码、验证码登录、第三方登录）；商品详情页承载转化（规格选择、用户评价、加入购物车/立即购买）；购物车页完成凑单与结算（商品勾选、数量步进器、优惠券、去结算）；我的页沉淀用户资产（订单、收货地址、客服）。'),
  h2('1.3 线框流程图'),
  img('/tmp/fy_doc/wireflow.png', 600, 215),
  caption('图1-3 线框流程图（页面跳转关系）'),
  body('线框流程图表达了 5 个页面之间的跳转关系：首页的商品卡片点击进入商品详情；详情页点击加入购物车进入购物车页；购物车点击去结算进入登录页；登录成功后进入我的页；我的页与首页通过底部导航互通，形成完整的页面闭环。'),

  h1('二、原型说明'),
  h2('2.1 注册登录页'),
  img('/tmp/fy_doc/page_login.png', shotW, shotH),
  caption('图2-1 注册登录页原型'),
  body('注册登录页是用户身份验证的唯一入口，页面顶部展示品牌 Logo 与欢迎语，中部为手机号与密码两个输入框，底部提供验证码登录、忘记密码及第三方登录（微信）等辅助登录方式。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['登录按钮', '点击', '校验手机号与密码非空后跳转到我的页'],
    ['验证码登录', '点击', '切换为短信验证码登录形态'],
    ['忘记密码', '点击', '进入找回密码流程提示'],
    ['返回热区', '点击', '返回来源页（首页或购物车）'],
  ]),
  h2('2.2 首页'),
  img('/tmp/fy_doc/page_home.png', shotW, shotH),
  caption('图2-2 首页原型'),
  body('首页自上而下分为搜索栏、新人券包提示条、活动 Banner、今日推荐商品卡片与底部导航五个区域。搜索栏支持按奶茶、小料、门店关键词检索；Banner 区域主推现摇现做 30 分钟达的服务承诺；今日推荐以双列卡片展示商品图、名称、价格与已售数据。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['搜索栏/搜索按钮', '点击', '激活搜索状态，按关键词过滤商品'],
    ['登录入口', '点击', '跳转注册登录页，领取新人券包'],
    ['商品卡片', '点击', '跳转对应商品详情页'],
    ['底部导航', '点击', '首页、购物车、我的三个页签互相切换'],
  ]),
  h2('2.3 商品详情页'),
  img('/tmp/fy_doc/page_detail.png', shotW, shotH),
  caption('图2-3 商品详情页原型'),
  body('商品详情页由商品主图、价格与已售信息、规格选择、用户评价与底部操作栏组成。底部操作栏提供加入购物车与立即购买两个转化出口，评价区展示买家评价与好评率，增强决策信任。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['规格选择', '点击', '在中杯/大杯、糖度冰量之间切换选中态'],
    ['加入购物车', '点击', '按当前选中规格将商品写入购物车'],
    ['立即购买', '点击', '携带当前规格直接进入结算流程'],
    ['返回热区', '点击', '返回首页列表'],
  ]),
  h2('2.4 购物车页'),
  img('/tmp/fy_doc/page_cart.png', shotW, shotH),
  caption('图2-4 购物车页原型'),
  body('购物车页展示收货地址、店铺信息与商品列表，每件商品支持勾选、数量步进器增减；页面下方提供优惠券提示与结算栏，实时显示合计金额，凑单提示条引导用户补足免配送费门槛。'),
  noteTable([
    ['区域', '交互', '说明'],
    ['商品勾选框', '点击', '切换选中态，合计金额联动更新'],
    ['数量步进器', '点击 + / −', '增减数量，小计与合计自动重算'],
    ['优惠券行', '点击', '展示可用优惠券与满减条件'],
    ['去结算按钮', '点击', '已登录直接结算，未登录跳转登录页'],
  ]),
  h2('2.5 我的页'),
  img('/tmp/fy_doc/page_mine.png', shotW, shotH),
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
  body('原型使用 Axure RP 制作，共 5 个页面、320 余个元件。核心要点：页面间跳转全部通过热区与用例事件完成；购物车数量步进器通过局部变量与用例条件实现数量增减和下限保护，小计、合计使用表达式实时联动；全局样式统一使用品牌色（奶茶棕 #8A4B2F）与圆角卡片风格，保证五个页面的视觉一致性。附件包含可编辑的 .rp 源文件（学生乙_商城项目.rp）与本文档。'),
];

const doc = new Document({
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

Packer.toBuffer(doc).then(buf => {
  fs.writeFileSync('/Users/zhaoruizhe/Desktop/project/T/iooL-0120/axure_hw/学生乙_原型图说明文档.docx', buf);
  console.log('docx written', buf.length, 'bytes');
});
