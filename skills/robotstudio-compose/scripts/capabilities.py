"""The planning vocabulary and the evidence available for each operation."""
from actions import FIELDS
from planning import require


CATALOG = {
    'model': ('统一工作站对象图','ABB 工艺规划、通用仿真或自建机构，含原始依赖','按世界坐标和 SI 单位载入，按对象 ID 更新副本并复核来源','依赖缺失、指纹不符、写入只读字段或无效引用','cell.json、input/、可选 binding.json'),
    'execute': ('统一后端执行','规划或模型、操作及对应后端','调度预检、编译、分阶段建站、执行或复验','路由不支持、证据不符、判据失败或缺证','模型指纹、原始结果、首错和待验项'),
    'assembly': ('装配树','米、弧度制连杆、关节、几何、限位和 TCP','正逆解、速度约束、生成 MJCF 与 RobotStudio 机构','装配环、超行程、接触或实测变换不符','resolved.json、model.xml、原生关节和工具帧'),
    'design': ('工作空间与目标点','有序目标、工艺输出、节拍、速度和资源限制','由任务比较直角与回转式机构，生成尺寸和控制程序','候选超限、接触、超时、原题复核失败','search.json、design.json 和入选 plan.json'),
    'audit-design': ('设计需求与候选记录','原题、完整搜索目录、可选替代控制规划及两轮原生记录','重做搜索，按原题复测原程序或新控制程序的轨迹与工艺输出','需求指纹不符、候选丢失、机构变化或实测不合格','逐项测量与两轮复判结果'),
    'certify': ('控制模块','带外部模块的 v3 规划与待屏蔽的输出','逐次核对任务、写入点、上升沿及同一调用的故障判据','未覆盖导出、借用其他任务的输出或局部判据漏报','certification.json、invocations 和正反例原始记录'),
    'control': ('在线控制','带 inputs 的 v3 规划、可选采样表或输入流','逐拍读取信号、仿真位置开关和上一拍状态，运行分支并回送控制命令','输入失效、超时、联锁或接触判据失败','samples.json、trace.json、run.json 与接触复判'),
    'audit-control': ('控制记录','原规划、模块与逐周期输入记录','重演控制并比较命令、决策、时钟与轨迹','输入或输出变动、截止时间矛盾、控制失败','reproduced、首错、实际执行过的决策'),
    'dynamics': ('双指夹持','物料、指垫、驱动、重力、运动和台面参数','对六自由度物料和受限执行器做接触积分','滑落、夹力不足、意外碰撞、失去支撑','model.xml、trace.jsonl、verdict.json'),
    'audit-dynamics': ('夹持试验记录','原规划和试验目录','从原始参数重建并重新积分','轨迹、模型或判据不一致','逐步接触力、饱和与支撑证据'),
    'topology': ('机械连接图','刚体端口、关节、驱动和回路约束','求解装配分支、传动和闭环运动，导出 v3 规划','超限、不可达、回路偏差或插值误差超限','装配树、trace.json 和合格的 plan.json'),
    'audit-topology': ('闭环复验','原始连接图与解算目录','重新求解并比较装配、传动与帧间误差','轨迹不一致或闭合超差','逐帧测量和帧间保守界'),
    'ability': ('控制能力库','带操作的请求和本地版本库','从程序抽取或按类型声明生成模块，正反验、发布、搜索和跨机构绑定','未通过认证、依赖冲突、重复版本或证据变更','版本、指纹、依赖锁与目标项目上的认证'),
    'rubric': ('跨域原题','受控原文与条款引用','在解题前锁定原题、要求和验收范围','错引、漏引或无法解释的量化条款','要求文件、独立指纹、人工待核行'),
    'batch-lock': ('原题批次','题单、原文、逐条引用和可选控制输入','按题号固化输入与验收依据','重复题号或要求未完整冻结','lock.json 和外部留存指纹'),
    'batch': ('批量盲测','冻结批次、指纹、按版本归档的交卷目录','逐份仿真和复验，记录首稿、修订、待核及缺交','篡改、漏交、未完成复核或原题不合格','batch.json 和逐题证据目录'),
    'examine': ('跨域工程','原题、冻结要求、外部指纹、规划与运行目录','重放并从原始记录独立测量每条要求','来源不一致、运行失败、实际指标不符','逐条原文、测量值、范围和缺口'),
    'native_choice': ('自建机构数字输入','单个数字输入及一个分支采样帧','运行中读取站内输入并锁存高低支','两支同轨、时刻不符、输入或运动不一致','真实输入、选择帧、两轮关节和输出'),
    'grip_check': ('ABB 搬运虚拟控制器','单次取放、下层检测和四路接线','读取已放件高度，执行 RAPID 条件握持','程序、接线、握持边沿、时长或支撑不符','RAPID 备份、运行指针和两轮实测'),
    'coat_check': ('ABB 喷涂与搬运虚拟控制器','取件位实时颜色和四对接线','锁存检色状态，执行固化等待或旁路','快照、信号、时长、程序指针或在位状态不符','RAPID 双分支、检色快照、互斥输出与实际等待行'),
    'preflight': ('原生规划','布局、工具、展开动作和验收条件','检查支撑、固定体、逆解、扫掠、工艺和时钟，按许可范围比较方案','缺少模型、不可达、穿插、吸放或节拍不符','preflight.json、各轮规划、评分和 run.json'),
    'equipment': ('本机设备库件或站包','可读的 .rslib 或 .rspag','只读提取机构、限位、工具和图形范围','引用缺失、格式不支持、单位或标定未知','来源、指纹、单位、提取结果及缺口'),
    'bridge': ('单工件搬运任务','通用规划和 ABB 设备绑定','转为显式六轴搬运任务，运行两端并核对同一组结果','未映射的动作、判据、位姿或时限不符','mapping.json、两端运行报告和 bridge.json'),
    'requirements': ('独立原题','题面内的规范条款或引用原文的独立规则','固化题面、条款和来源','条款不完整、未引用或与原文不符','带指纹的要求文件及未覆盖片段'),
    'judge': ('通用仿真工程','原题、独立要求、规划和实际运行目录或工程 ZIP','重放并从原始帧独立核对','来源变化、回放失败或实际指标不符','逐条原文、测量值、差异及缺口'),
    'locate': ('布局对象','已解析的父坐标系和位姿','变换到世界系','父系循环、重名','PIM 世界矩阵、compare'),
    'mount': ('机械臂与工具','库工具或已知高度的吸具','法兰安装并读取 TCP','安装或 TCP 不符','附件、首尾安装日志、tcp、nozzle'),
    'joint': ('机器人','已解析目标点及速度','关节运动到逆解点','无逆解或控制器停机','RAPID MoveAbsJ、关节采样'),
    'linear': ('机器人','已解析目标点及速度','直线运动到逆解点','路径不可达','RAPID MoveL、TCP 采样'),
    'set': ('任务 DO','输出有唯一写入方','改变输出电平','端口方向或复位错误','SetDO、实际边沿'),
    'wait': ('任务 DI','已接线的输入','等待指定电平','超时、循环等待','WaitDI、任务状态和边沿'),
    'grip': ('真空吸具','已到取件点且工件空闲','请求吸附','重复持有或吸附偏移','Vacuum 上升沿、相对位姿'),
    'release': ('真空吸具','持有本件且已到放置点','请求释放','空放或未到位','Vacuum 下降沿、工件停留及撤离'),
    'transfer': ('搬运任务','起点、终点及撤离高度','展开接近、取放、抬升和撤离','路径与 via 断言不符','actions.json、实测 transfers'),
    'repeat': ('动作序列','有限次数和有效子步骤','逐次展开','嵌套或动作数量超限','带次数的步骤 ID'),
    'when': ('动作序列','批次喷涂标志已知','按工件选择子步骤','分支破坏联锁','分件指令与信号窗口'),
    'delay': ('任务或站','已声明时长','延迟后续动作','超时','WaitTime 或站级指令、仿真时钟'),
    'convey': ('两段 Guide 400','等高、沿负 X、交接位有效','输送到段末','接缝、速度或交接错误','实测分段位置与耗时'),
    'exchange': ('工作站','任务及握手已接线','请求、应答、复位','上游缺失或超时','时序、任务状态、连接'),
    'complete': ('工作站','最后一次释放并完成握手','完成数增加一','工件仍被占用或重复计数','CompletedCount、工件 ID'),
    'assert.release': ('逐件及整盘','释放数和槽位独立声明','复判释放与摆放','错件、越界、重叠或缺支撑','transfers、stack'),
    'assert.spray': ('喷枪与工件','喷涂任务及路径','复判喷涂或跳喷','方向、间距、颜色或窗口错误','喷嘴 TCP 与工件相对轨迹'),
    'patch': ('静态叶子零件','源摘要、稳定 ID、无依赖','修改副本并回读','依赖未知或超范围','成员和对象差异'),
    'probe': ('单站静态副本','原包、变更单、仅有顶层本地零件的候选包','独立解包并核对全部世界矩阵','变更范围、会话或位姿不符','原生解包日志、零件清单、世界矩阵'),
    'replan': ('绑定规划的原生包','原规划、原包及新规划','定位受影响点位，生成从空站重建的目录','原件指纹或引用不符','规划差异、建站逆解、RAPID 目标及两轮落位'),
    'step': ('STEP 工件或吸具','源文件、摘要、尺寸及约定原点','导入几何并核对包围盒','导入器缺失、尺寸或原点异常','导入日志、工件 geometry'),
    'shared': ('同一虚拟控制器的两台机械臂','独立任务、机械单元及信号名','同时执行搬运与喷涂任务','机组、任务或接口冲突','SYS.cfg、EIO.cfg、任务备份及两路状态'),
    'watch': ('机械臂及指定布局对象对','声明对象对、最大间隔和单步角差','按仿真 Tick 采样，可同时检查全站','碰撞、角差超限或采样中断','watch 逐帧关节角、碰撞对、时间区间'),
    'full_cell': ('ABB 原生全站几何','已标定机器人、连杆、工具、工件和环境','按仿真 Tick 检查全部无序对象对，逐项复核接触例外','漏对、漏帧、计数冲突、非预期接触或随动异常','站内装配、逐对命中区间、逐帧碰撞数、可见性和世界位置'),
    'continuous': ('全站相邻采样区间','启用全站检查并保存刚体端点与间距下界','按世界原点直线移动和姿态最短弧 SLERP 复核每对刚体','插值碰撞、间距不足以判定或记录缺失','watch.cell.sweep、区间计数、排除项和问题区间'),
    'factory': ('双臂虚拟产线','带 process.dispatch 的双机规划','编排订单和共享供气，生成首跑材料','资源冲突、交期超时或排程异常','schedule.json、阻断试验和首跑目录'),
    'audit-factory': ('产线排程或原生记录','原规划及准备目录或站包和两轮证据','重建排程或核对两轮调度、程序指针及全站碰撞','排程不一致、单轮、未解区间或碰撞','staged、accepted 或 blocked，交付另用 run --evidence'),
    'run': ('完整规划或已有两轮证据','新输出目录，原生执行需 Windows 交互桌面','分阶段验收并归档','阶段失败、超时或证据不足','run.json、两轮采集清单及交付包'),
}


def capabilities(key=None):
    require(key is None or key in CATALOG,'未知能力 '+str(key))
    items={}
    for op,(obj,pre,effect,failure,evidence) in CATALOG.items():
        if key is not None and key!=op:
            continue
        level={'model':'四类规划和原始依赖可按字节重载，允许的改动见 graph.edits 和 capabilities',
               'execute':'按后端和操作区分预览、待验、失败及交付，详情见 discover --unified',
               'assembly':'v3 站内 Mechanism 和 SmartComponent，运动学只预览，交付需 MuJoCo 接触复判',
               'design':'XYZ 与 RPP，受限搜索结构、路径、程序和工艺参数，返回已试候选中的合格方案',
               'audit-design':'XYZ 与 RPP 均已两轮实测复判',
               'certify':'默认 MuJoCo，显式 kinematic 仅检查逻辑',
               'control':'仿真反馈、外部数字量和模拟量，按需推进或单调时钟软实时',
               'audit-control':'按已记录的样本与时钟复算，无硬件时延认证',
               'dynamics':'MuJoCo 双指平行夹爪与箱体，含重力和摩擦',
               'audit-dynamics':'同引擎和数值环境复算',
               'topology':'支持平面及空间回路、齿轮、带和丝杠关系',
               'audit-topology':'闭环与传动运动学，动力学另验',
               'ability':'本地数据模块，发布和跨装配复用均须重测',
               'rubric':'control、dynamics、topology 三类受控条款',
               'batch-lock':'冻结题单和控制输入，测评前单独保存指纹',
               'batch':'每题一份首稿、至多两次修订。人工待核保留在分母中',
               'examine':'按 scope_complete 和 coverage 判断人工待核条件',
               'native_choice':'RobotStudio 6.08 同包实测两条分支，限一次数字选择',
               'grip_check':'RobotWare 6.08 两层码垛首跑和独立复开',
               'coat_check':'双虚拟控制器执行喷涂件与跳喷件两种等待，固化以数字输出表示',
               'full_cell':'IRB6700、IRB2600 和 ECCO 喷枪，逐采样时刻核对全站',
               'continuous':'已复验采样间挡板穿越和间距不足。真实 RobotWare 采样间路径待核',
               'factory':'双虚拟控制器、双订单、共享供气及轮换调度，生成目录仅供首跑',
               'audit-factory':'RobotStudio 6.08 独立进程复开，27 个对象、351 对，按约定插值检查区间',
               'preflight':'IRB6700_200_260__04 和 IRB2600_12_165_C_01 已与实测记录对照，原生两轮验收另行执行',
               'equipment':'本机库件与原生包只读核验，新增型号仍需运动学校准',
               'bridge':'单机单工件，必须取得原生首跑和独立复开后才判交付',
               'requirements':'独立于规划冻结原题条款，按 coverage、scope_complete 判断已引用的条件是否仍待核实',
               'judge':'通用工程回放和原题复核，不代替原生复开',
               'patch':'外来静态站副本原生重开','probe':'双零件静态站原生重开','replan':'单机基座、工具、托盘变更后重建，首跑及独立重开',
               'step':'工件原生首跑及独立重开，吸具待实测','watch':'两轮指定对象对采样',
               'run':'Windows 原生两轮及跨机证据归档'}.get(op,'原生首跑及独立重开')
        fields=FIELDS.get(op,'').split()
        fields={'model':['plan|cell','--out?','--changes?','--binding?','--fingerprint?'],
                'execute':['plan|cell','--action?','--backend?','--out?','--project?','--binding?','--install?|--evidence?','--fingerprint?','--candidate?','--block?','--retry?'],
                'assembly':['version','assembly','program','checks','modules?','obstacles?','inputs?','native_choice?'],'design':['request','--out','--backend?'],
                'audit-design':['request','directory','--evidence?','--fingerprint?','--backend?'],
                'certify':['plan','--block','--out','--backend?'],
                'control':['plan','--out','--inputs?|--stream?','--realtime?'],
                'dynamics':['plan','--out'],'topology':['plan','--out'],
                'ability':['request','--store','--out?'],
                'batch-lock':['suite','--out'],'batch':['lock','submissions','--fingerprint','--prior?','--out'],
                'rubric':['brief','--rules','--out'],'examine':['brief','contract','plan','project','--fingerprint'],
                'native_choice':['input','tick'],'grip_check':['deck_ms','stack_ms','timeout_ms'],
                'coat_check':['bare_ms','coated_ms','timeout_ms'],
                'watch':['pairs','max_gap_ms','max_step_deg','full_cell?','continuous?'],
                'full_cell':['watch.full_cell','layout.<gun>.spacer_mm?'],
                'continuous':['watch.full_cell','watch.continuous'],
                'factory':['plan','--out'],'audit-factory':['plan','directory'],
                'preflight':['plan','--out','--try-clear?','--search?'], 'equipment':['file|directory'],
                'requirements':['brief','--rules?','--out'], 'judge':['brief','contract','plan','project','--fingerprint?'],
                'bridge':['plan','binding','--out','--backend?','--install?|--evidence?']}.get(op,fields)
        if op in ('wait','exchange'):fields.append('timeout_ms?')
        if op in ('audit-control','audit-dynamics','audit-topology'):fields=['plan','directory']
        items[op]=dict(object=obj,fields=fields,requires=pre,effect=effect,failure=failure,evidence=evidence,verified=level)
        if op in ('model','execute'):
            items[op].update(units=['m','rad','s'],discover='rsq discover --unified')
        if op in ('assembly','design','audit-design','certify','control','audit-control','native_choice','ability'):
            items[op].update(units=['m','rad','s'],discover='rsq discover --kind assembly')
        if op in ('dynamics','audit-dynamics','topology','audit-topology','rubric','examine'):
            items[op]['units']=['m','rad','s','kg','N'] if 'dynamics' in op else ['m','rad','s']
    return dict(ok=True,robotstudio='6.08',robotware='6.08',units=dict(position='mm',angle='deg',time='ms',speed='mm/s'),
                capabilities=items,limits=['一个搬运任务，可加一个喷涂任务，双机支持分控或同控双任务',
                    '输送限两段沿负 X 的 Guide 400','watch 检查指定对象对，full_cell 扩至全站采样时刻。加 continuous 可核对相邻采样间的约定插值，实际控制器路径待核',
                    'replan 从规划重建，原包中规划外的手工改动不会迁移'])
