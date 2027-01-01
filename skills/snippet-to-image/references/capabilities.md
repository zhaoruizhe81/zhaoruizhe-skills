# 软件、视图和截图区域

版本 9.3.0。共 38 个插件，158 种软件与视图组合，另有 15 种带框变体，39 套 GUI 模板，90 个公开参数。

本页由注册表生成。完整字段见 [JSON 清单](capabilities.json)，组合限制与示例见[使用说明](renderer-selection.md)。

## 预设与别名

`--app` 可填应用 ID 或样式名。`auto` 按内容判定视图。固定版本的别名优先使用表中的版本。

| `--app` | 应用 | 默认视图 | 固定版本 |
|---|---|---|---|
| `access` | `access` | `datasheet` | — |
| `bailian` | `bailian` | `workflow` | — |
| `cisco` | `packet-tracer` | `topology` | — |
| `cmd` | `cmd` | `auto` | — |
| `coze` | `coze` | `chat` | — |
| `deepseek` | `deepseek` | `chat` | — |
| `devcpp` | `devcpp` | `auto` | — |
| `doubao` | `doubao` | `chat` | — |
| `eclipse` | `eclipse` | `editor` | — |
| `ensp` | `ensp` | `topology` | — |
| `hadoop` | `hadoop` | `namenode` | — |
| `haimian` | `haimian` | `custom` | — |
| `idea` | `idea` | `auto` | — |
| `jianying` | `jianying` | `editor` | — |
| `jimeng` | `jimeng` | `image` | — |
| `jupyter` | `jupyter` | `notebook` | — |
| `jy` | `jianying` | `editor` | — |
| `keil` | `keil` | `auto` | — |
| `kimi` | `kimi` | `chat` | — |
| `kling` | `kling` | `video` | — |
| `msaccess` | `access` | `datasheet` | — |
| `mysql` | `mysql` | `auto` | — |
| `navicat` | `navicat` | `auto` | — |
| `navicat-dark` | `navicat` | `auto` | — |
| `packet-tracer` | `packet-tracer` | `topology` | — |
| `powershell` | `powershell` | `auto` | — |
| `pt` | `packet-tracer` | `topology` | — |
| `pycharm` | `pycharm` | `auto` | — |
| `python-idle` | `python-idle` | `auto` | — |
| `qwen` | `qwen` | `chat` | — |
| `server` | `windows-server` | `dashboard` | — |
| `spark` | `spark` | `jobs` | — |
| `sqlserver` | `ssms` | `query` | — |
| `ssms` | `ssms` | `query` | — |
| `ssms18` | `ssms` | `query` | 18 |
| `ssms19` | `ssms` | `query` | 19 |
| `ubuntu` | `ubuntu` | `auto` | — |
| `vm` | `vmware` | `console` | — |
| `vmware` | `vmware` | `console` | — |
| `vscode` | `vscode` | `auto` | — |
| `vscode-dark` | `vscode` | `auto` | — |
| `vscode-light` | `vscode` | `auto` | — |
| `wanxiang` | `wanxiang` | `image` | — |
| `wenxin` | `wenxin` | `chat` | — |
| `win10` | `windows-client` | `desktop` | 10 |
| `win11` | `windows-client` | `desktop` | 11 |
| `windows` | `windows-client` | `desktop` | — |
| `windows-client` | `windows-client` | `desktop` | — |
| `windows-server` | `windows-server` | `dashboard` | — |
| `winserver` | `windows-server` | `dashboard` | — |
| `wireshark` | `wireshark` | `packets` | — |
| `xinghuo` | `xinghuo` | `chat` | — |
| `xshell` | `xshell` | `terminal` | — |
| `yuanbao` | `yuanbao` | `chat` | — |

## 视图

通用行适用于未选预设的内容。窗口模式按 `--frame` 列出。默认模式有两项时，第二项用于同时提供源代码和日志的窗口。专属字段使用清单中的拼写。

| 应用 | `--view` | 模板或文档 | 窗口模式 | 默认模式 | 专属字段 |
|---|---|---|---|---|---|
| 通用 | `editor` | 文档 | `none` | `none` | — |
| 通用 | `terminal` | 文档 | `none` | `none` | — |
| access | `datasheet` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab` |
| access | `designer` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab`、`panel` |
| access | `explorer` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node` |
| access | `form` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab`、`panel`、`record` |
| access | `query` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab`、`panel`、`highlight_lines` |
| access | `relationships` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab`、`panel` |
| access | `report` | access | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`database`、`node`、`tabs`、`active_tab`、`panel` |
| bailian | `workflow` | bailian | `workspace`、`session`、`none` | `workspace` | `width` |
| cmd | `console` | cmd | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| cmd | `terminal` | 文档 | `none` | `none` | — |
| cmd | `terminal` | cmd | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`rows`、`box`、`right_input`、`right_text`、`split`、`focus`、`right_box` |
| cmd | `windows-terminal` | cmd | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`rows`、`box`、`right_input`、`right_text`、`split`、`focus`、`right_box` |
| coze | `agent` | coze | `workspace`、`session`、`none` | `workspace` | `width` |
| coze | `chat` | coze | `workspace`、`session`、`none` | `workspace` | `width` |
| coze | `workflow` | coze | `workspace`、`session`、`none` | `workspace` | `width` |
| deepseek | `chat` | deepseek | `workspace`、`session`、`none` | `workspace` | `width` |
| devcpp | `build` | devcpp | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text` |
| devcpp | `editor` | devcpp | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints` |
| devcpp | `run` | 文档 | `none` | `none` | — |
| devcpp | `run` | devcpp | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`editor_input`、`editor_text` |
| doubao | `chat` | doubao | `workspace`、`session`、`none` | `workspace` | `width` |
| eclipse | `debug` | eclipse | `workspace`、`session`、`none` | `session`、`workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text`、`run_name`、`variable` |
| eclipse | `editor` | eclipse | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints` |
| eclipse | `project` | eclipse | `session`、`none` | `session` | `width`、`project`、`project_tree` |
| eclipse | `run` | eclipse | `workspace`、`session`、`none` | `session`、`workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text`、`run_name` |
| ensp | `client` | ensp | `workspace`、`session`、`none` | `workspace` | `width` |
| ensp | `config` | ensp | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| ensp | `console` | ensp | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| ensp | `terminal` | ensp | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| ensp | `topology` | ensp | `workspace`、`session`、`none` | `workspace` | `width`、`node`、`icon_color`、`show_ports` |
| hadoop | `datanode` | hadoop | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| hadoop | `datanodes` | hadoop | `workspace`、`session`、`none` | `workspace` | `width` |
| hadoop | `namenode` | hadoop | `workspace`、`session`、`none` | `workspace` | `width` |
| hadoop | `yarn` | hadoop | `workspace`、`session`、`none` | `workspace` | `width` |
| haimian | `agent` | haimian | `workspace`、`session`、`none` | `workspace` | `width` |
| haimian | `custom` | haimian | `workspace`、`session`、`none` | `workspace` | `width` |
| idea | `debug` | idea | `session`、`workspace`、`none` | `session` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text`、`run_name` |
| idea | `editor` | 文档 | `none` | `none` | — |
| idea | `editor` | idea | `session`、`workspace` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints` |
| idea | `project` | idea | `none` | `none` | `width`、`project`、`project_tree` |
| idea | `run` | idea | `session`、`workspace`、`none` | `session` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text`、`run_name` |
| idea | `terminal` | 文档 | `none` | `none` | — |
| jianying | `captions` | jianying | `workspace`、`session`、`none` | `workspace` | `width`、`project`、`playhead`、`node` |
| jianying | `editor` | jianying | `workspace`、`session`、`none` | `workspace` | `width`、`project`、`playhead`、`node`、`panel` |
| jianying | `export` | jianying | `workspace`、`session`、`none` | `workspace` | `width`、`project`、`playhead`、`node` |
| jianying | `home` | jianying | `workspace`、`session`、`none` | `workspace` | `width`、`project` |
| jianying | `timeline` | jianying | `workspace`、`session`、`none` | `workspace` | `width`、`project`、`playhead`、`node` |
| jimeng | `image` | jimeng | `workspace`、`session`、`none` | `workspace` | `width` |
| jimeng | `video` | jimeng | `workspace`、`session`、`none` | `workspace` | `width` |
| jupyter | `notebook` | jupyter | `workspace`、`session`、`none` | `workspace` | `width`、`cells`、`active_cell`、`split_cells`、`notebook_name`、`execution_count`、`cell_output` |
| keil | `build` | 文档 | `none` | `none` | — |
| keil | `build` | keil | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`editor_input`、`editor_text` |
| keil | `debug` | keil | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`register`、`variable`、`memory`、`editor_input`、`editor_text` |
| keil | `editor` | keil | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name` |
| keil | `memory` | keil | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`memory`、`editor_input`、`editor_text` |
| keil | `registers` | keil | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`register`、`editor_input`、`editor_text` |
| keil | `watch` | keil | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`run_name`、`variable`、`editor_input`、`editor_text` |
| kimi | `chat` | kimi | `workspace`、`session`、`none` | `workspace` | `width` |
| kling | `image` | kling | `workspace`、`session`、`none` | `workspace` | `width` |
| kling | `video` | kling | `workspace`、`session`、`none` | `workspace` | `width` |
| mysql | `client` | mysql | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`tables`、`connection`、`database`、`panel` |
| mysql | `connection` | mysql | `workspace`、`session`、`none` | `workspace` | `width`、`connection`、`database`、`panel` |
| mysql | `terminal` | 文档 | `none` | `none` | — |
| mysql | `terminal` | mysql | `workspace`、`session` | `workspace` | `width`、`rows`、`connection`、`database`、`panel` |
| navicat | `editor` | 文档 | `none` | `none` | — |
| navicat | `editor` | navicat/query | `session`、`workspace` | `workspace` | `width`、`tabs`、`active_tab`、`connection`、`database`、`tables` |
| navicat | `messages` | 文档 | `none` | `none` | — |
| navicat | `query` | navicat/query | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`connection`、`database`、`tables`、`active_result` |
| navicat | `result` | 文档 | `none` | `none` | — |
| navicat | `structure` | 文档 | `none` | `none` | — |
| navicat | `terminal` | navicat | `none`、`session` | `none` | `width` |
| packet-tracer | `browser` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width` |
| packet-tracer | `config` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| packet-tracer | `console` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| packet-tracer | `desktop` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width` |
| packet-tracer | `setup` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| packet-tracer | `terminal` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| packet-tracer | `topology` | packet-tracer | `workspace`、`session`、`none` | `workspace` | `width`、`node`、`show_ports` |
| powershell | `console` | powershell | `workspace`、`session`、`none` | `workspace` | `width`、`rows`、`box` |
| powershell | `ise` | powershell | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`editor_input`、`editor_text`、`current_line`、`rows`、`box` |
| powershell | `terminal` | 文档 | `none` | `none` | — |
| powershell | `terminal` | powershell | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`rows`、`box`、`right_input`、`right_text`、`split`、`focus`、`right_box` |
| powershell | `windows-terminal` | powershell | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`rows`、`box`、`right_input`、`right_text`、`split`、`focus`、`right_box` |
| pycharm | `debug` | pycharm | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`interpreter`、`variable`、`run_name`、`editor_input`、`editor_text` |
| pycharm | `editor` | 文档 | `none` | `none` | — |
| pycharm | `editor` | pycharm | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`interpreter` |
| pycharm | `interpreter` | pycharm | `workspace`、`session`、`none` | `workspace` | `width`、`interpreter`、`project` |
| pycharm | `run` | 文档 | `none` | `none` | — |
| pycharm | `run` | pycharm | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`interpreter`、`run_name`、`editor_input`、`editor_text` |
| pycharm | `terminal` | 文档 | `none` | `none` | — |
| pycharm | `terminal` | pycharm | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`interpreter`、`editor_input`、`editor_text` |
| python-idle | `editor` | 文档 | `none` | `none` | — |
| python-idle | `editor` | python-idle | `workspace`、`session` | `workspace` | `width`、`current_line` |
| python-idle | `run` | python-idle | `workspace`、`session`、`none` | `session`、`workspace` | `width`、`current_line`、`rows`、`editor_input`、`editor_text`、`run_name` |
| python-idle | `shell` | python-idle | `workspace`、`session`、`none` | `workspace` | `width`、`current_line`、`rows` |
| python-idle | `terminal` | 文档 | `none` | `none` | — |
| python-idle | `terminal` | python-idle | `workspace`、`session` | `workspace` | `width`、`current_line`、`rows` |
| qwen | `chat` | qwen | `workspace`、`session`、`none` | `workspace` | `width` |
| spark | `executors` | spark | `workspace`、`session`、`none` | `workspace` | `width` |
| spark | `job` | spark | `workspace`、`session`、`none` | `workspace` | `width`、`job_id` |
| spark | `jobs` | spark | `workspace`、`session`、`none` | `workspace` | `width` |
| spark | `sql` | spark | `workspace`、`session`、`none` | `workspace` | `width`、`query_id` |
| spark | `stage` | spark | `workspace`、`session`、`none` | `workspace` | `width`、`stage_id` |
| spark | `stages` | spark | `workspace`、`session`、`none` | `workspace` | `width` |
| ssms | `backup` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database` |
| ssms | `connect` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database` |
| ssms | `data` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`panel`、`node` |
| ssms | `database` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`panel` |
| ssms | `designer` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`node` |
| ssms | `diagram` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`node` |
| ssms | `explorer` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`node` |
| ssms | `messages` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab` |
| ssms | `plan` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`node`、`query_id` |
| ssms | `query` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`panel`、`current_line`、`highlight_lines`、`active_result` |
| ssms | `restore` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database` |
| ssms | `result` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`tables`、`tabs`、`active_tab`、`active_result` |
| ssms | `security` | ssms | `workspace`、`session`、`none` | `workspace` | `width`、`catalog_file`、`connection`、`database`、`panel` |
| ubuntu | `desktop` | ubuntu | `workspace`、`none` | `workspace` | `width`、`node` |
| ubuntu | `files` | ubuntu | `session`、`workspace`、`none` | `session` | `width`、`node`、`panel` |
| ubuntu | `settings` | ubuntu | `session`、`workspace`、`none` | `session` | `width`、`node`、`panel` |
| ubuntu | `terminal` | 文档 | `none` | `none` | — |
| ubuntu | `terminal` | ubuntu | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`rows`、`box` |
| vmware | `console` | vmware | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`vm_name`、`rows`、`box` |
| vmware | `settings` | vmware | `session`、`none`、`workspace` | `session` | `width`、`vm_device` |
| vmware | `summary` | vmware | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`vm_name` |
| vscode | `debug` | vscode | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`variable`、`run_name`、`editor_input`、`editor_text` |
| vscode | `editor` | 文档 | `none` | `none` | — |
| vscode | `editor` | vscode | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints` |
| vscode | `problems` | vscode | `workspace`、`session`、`none` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text` |
| vscode | `terminal` | 文档 | `none` | `none` | — |
| vscode | `terminal` | vscode | `workspace`、`session` | `workspace` | `width`、`tabs`、`active_tab`、`project`、`project_tree`、`current_line`、`breakpoints`、`editor_input`、`editor_text` |
| wanxiang | `image` | wanxiang | `workspace`、`session`、`none` | `workspace` | `width` |
| wanxiang | `video` | wanxiang | `workspace`、`session`、`none` | `workspace` | `width` |
| wenxin | `agent` | wenxin | `workspace`、`session`、`none` | `workspace` | `width` |
| wenxin | `chat` | wenxin | `workspace`、`session`、`none` | `workspace` | `width` |
| wenxin | `image` | wenxin | `workspace`、`session`、`none` | `workspace` | `width` |
| windows-client | `browser` | windows-client | `workspace`、`session`、`none` | `workspace` | `width` |
| windows-client | `control` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `desktop` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel` |
| windows-client | `devices` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `disks` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-client | `domain` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel` |
| windows-client | `events` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-client | `explorer` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `ipv4` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `login` | windows-client | `workspace`、`session`、`none` | `workspace` | `width` |
| windows-client | `policy` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-client | `registry` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-client | `services` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `settings` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `sharing` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `tasks` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-client | `terminal` | windows-client | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`rows`、`box` |
| windows-server | `ad` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-server | `dashboard` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel` |
| windows-server | `dhcp` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-server | `dns` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-server | `gpo` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-server | `iis` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-server | `ipv4` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| windows-server | `roles` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`node` |
| windows-server | `sharing` | windows-server | `workspace`、`session`、`none` | `workspace` | `width`、`panel`、`node` |
| wireshark | `bytes` | wireshark | `none`、`session`、`workspace` | `none` | `width`、`packet_number`、`packet_field` |
| wireshark | `details` | wireshark | `none`、`session`、`workspace` | `none` | `width`、`packet_number`、`packet_field` |
| wireshark | `list` | wireshark | `none`、`session`、`workspace` | `none` | `width`、`packet_number` |
| wireshark | `packets` | wireshark | `workspace`、`session`、`none` | `workspace` | `width`、`packet_number`、`packet_field` |
| xinghuo | `agent` | xinghuo | `workspace`、`session`、`none` | `workspace` | `width` |
| xinghuo | `chat` | xinghuo | `workspace`、`session`、`none` | `workspace` | `width` |
| xinghuo | `knowledge` | xinghuo | `workspace`、`session`、`none` | `workspace` | `width` |
| xshell | `terminal` | xshell | `session`、`none` | `session` | `width`、`tabs`、`active_tab`、`right_input`、`right_text`、`clock`、`right_tabs`、`right_active_tab`、`focus`、`split`、`rows`、`box`、`right_box` |
| yuanbao | `chat` | yuanbao | `workspace`、`session`、`none` | `workspace` | `width` |

## 模板与截图区域

各行列出该模板全部视图的区域。`--region` 只接受当前画面中可见的区域。

文档按内容支持 `workspace`、`text`、`query`、`grid`、`messages`、`line-N`。`line-N` 从本页第 1 个显示行算起，组合图中指查询行。

| 模板 | 界面版本 | 语言 | 区域名 |
|---|---|---|---|
| `access` | `2019` | `zh-CN`、`en-US` | `workspace`、`ribbon`、`tools`、`navigation`、`object`、`tabs`、`active-tab`、`main`、`status`、`sheet`、`grid`、`cell`、`totals`、`records`、`designer`、`field`、`properties`、`help`、`diagram`、`table`、`relation`、`integrity`、`query`、`qbe`、`criteria`、`sql`、`selection`、`parameter`、`form`、`control`、`subform`、`report`、`page`、`group`、`detail`、`design`、`property-sheet`、`design-control` |
| `bailian` | `default` | `zh-CN` | `workspace`、`header`、`sidebar`、`canvas`、`toolbar`、`selected-node`、`config`、`trial`、`trace`、`output`、`publish-button` |
| `cmd` | `default` | `zh-CN`、`en-US` | `workspace`、`tabs`、`active-tab`、`tab-bar`、`console`、`terminal`、`left`、`right`、`left-terminal`、`right-terminal`、`splitter` |
| `coze` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`thread`、`composer`、`send-button`、`persona`、`settings`、`preview`、`canvas`、`selected-node`、`trial`、`toolbar`、`run-button` |
| `deepseek` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`think-button`、`search-button`、`send-button` |
| `devcpp` | `5` | `zh-CN` | `workspace`、`editor`、`project`、`toolbar`、`console`、`current-line`、`diagnostics` |
| `doubao` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`model`、`send-button` |
| `eclipse` | `default` | `en-US` | `workspace`、`editor`、`source`、`current-line`、`active-tab`、`console`、`tool-window`、`project`、`tabs`、`toolbar`、`outline`、`debug`、`variables`、`status` |
| `ensp` | `1.3.00.200T` | `zh-CN`、`en-US` | `workspace`、`toolbar`、`palette`、`models`、`canvas`、`selected-device`、`port`、`status`、`tabs`、`active-tab`、`console`、`config`、`ipv4`、`ipv6`、`dns`、`client`、`response`、`download` |
| `hadoop` | `3.4.2` | `en-US` | `workspace`、`navbar`、`content`、`overview`、`summary`、`histogram`、`nodes`、`block-pools`、`volumes`、`metrics`、`applications` |
| `haimian` | `default` | `zh-CN` | `workspace`、`sidebar`、`form`、`lyrics`、`style`、`generate-button`、`songs`、`active-song`、`thread`、`composer`、`send-button` |
| `idea` | `default` | `en-US` | `workspace`、`editor`、`source`、`current-line`、`active-tab`、`console`、`tool-window`、`project`、`tabs`、`toolbar` |
| `jianying` | `default` | `zh-CN` | `workspace`、`topbar`、`library`、`player`、`preview`、`inspector`、`captions`、`timeline`、`toolbar`、`tracks`、`ruler`、`clip`、`home`、`drafts`、`create`、`export`、`export-settings`、`cover` |
| `jimeng` | `default` | `zh-CN` | `workspace`、`sidebar`、`composer`、`controls`、`generate-button`、`first-record`、`first-gallery`、`topbar`、`content`、`input` |
| `jupyter` | `7` | `en-US` | `workspace`、`title`、`menu`、`toolbar`、`kernel`、`notebook`、`active-cell`、`input`、`first-output` |
| `keil` | `5` | `en-US` | `workspace`、`editor`、`project`、`toolbar`、`console`、`current-line`、`registers`、`watch`、`memory` |
| `kimi` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`model`、`send-button` |
| `kling` | `default` | `zh-CN` | `workspace`、`sidebar`、`composer`、`controls`、`generate-button`、`first-record`、`first-gallery`、`editor`、`keyframes`、`history`、`records`、`toolbar` |
| `mysql` | `8.0` | `en-US`、`zh-CN` | `workspace`、`connection`、`dialog`、`parameters`、`hostname`、`port`、`username`、`password`、`test-connection`、`database`、`menu`、`toolbar`、`tree`、`navigator`、`tabs`、`query`、`editor`、`execute`、`results`、`grid`、`selected-cell`、`output`、`status`、`console`、`prompt`、`error`、`table` |
| `navicat` | `default` | `zh-CN` | `workspace`、`toolbar`、`console` |
| `navicat/query` | `default` | `zh-CN` | `workspace`、`toolbar`、`tree`、`query`、`tabs`、`query-toolbar`、`connection`、`run-button`、`editor`、`results`、`result-tabs`、`grid`、`selected-cell` |
| `packet-tracer` | `8.2.0` | `en-US`、`zh-CN` | `workspace`、`toolbar`、`canvas`、`logical`、`modes`、`selected-device`、`port`、`palette`、`models`、`pdus`、`tabs`、`active-tab`、`desktop`、`config`、`ipv4`、`ipv6`、`console`、`browser`、`page`、`address`、`setup`、`wan`、`lan`、`dhcp` |
| `powershell` | `default` | `zh-CN`、`en-US` | `workspace`、`tabs`、`active-tab`、`tab-bar`、`console`、`terminal`、`left`、`right`、`left-terminal`、`right-terminal`、`splitter`、`menu`、`toolbar`、`editor`、`script`、`source`、`current-line`、`output`、`status` |
| `pycharm` | `default` | `en-US` | `workspace`、`editor`、`source`、`current-line`、`active-tab`、`console`、`tool-window`、`project`、`tabs`、`toolbar`、`debug`、`frames`、`variables`、`interpreter`、`packages`、`status` |
| `python-idle` | `default` | `en-US` | `workspace`、`menu`、`run-menu`、`shell-menu`、`editor`、`source`、`current-line`、`shell`、`console`、`prompt`、`restart`、`output`、`error`、`status`、`editor-status`、`shell-status` |
| `qwen` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`model`、`think-button`、`send-button` |
| `spark` | `3.5.7` | `en-US` | `workspace`、`navbar`、`content`、`summary`、`jobs`、`stages`、`timeline`、`dag`、`metrics`、`tasks`、`executors`、`sql`、`plan` |
| `ssms` | `19`、`18` | `zh-CN`、`en-US` | `workspace`、`menu`、`toolbar`、`execute`、`database`、`explorer`、`tree`、`object`、`tabs`、`main`、`editor`、`selection`、`results`、`grid`、`cell`、`messages`、`error`、`status`、`designer`、`column`、`properties`、`diagram`、`table`、`plan`、`operator`、`statement`、`server`、`authentication`、`dialog`、`pages`、`files`、`roles`、`membership`、`permissions`、`destination`、`sets` |
| `ubuntu` | `22.04` | `zh-CN`、`en-US` | `workspace`、`desktop`、`wallpaper`、`topbar`、`clock`、`dock`、`applications`、`window`、`toolbar`、`sidebar`、`terminal`、`tabs`、`active-tab`、`files`、`path`、`file-list`、`selected-file`、`settings`、`settings-panel`、`selected-setting`、`selected-node` |
| `vmware` | `17` | `zh-CN` | `workspace`、`toolbar`、`library`、`tabs`、`status`、`summary`、`devices`、`preview`、`details`、`start-button`、`settings-button`、`console`、`terminal`、`desktop`、`settings`、`device-list`、`selected-device`、`device-panel` |
| `vscode` | `default` | `zh-CN` | `workspace`、`activity`、`project`、`tabs`、`active-tab`、`breadcrumbs`、`editor`、`source`、`current-line`、`debug`、`variables`、`breakpoints`、`toolbar`、`panel`、`console`、`problems`、`status` |
| `wanxiang` | `default` | `zh-CN` | `workspace`、`sidebar`、`composer`、`controls`、`generate-button`、`first-record`、`first-gallery`、`topbar`、`content`、`input` |
| `wenxin` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`send-button`、`agent`、`studio`、`first-record`、`first-gallery` |
| `windows-client` | `11`、`10` | `zh-CN`、`en-US` | `workspace`、`desktop`、`start`、`taskbar`、`account`、`explorer`、`navigation`、`commands`、`files`、`mapping`、`selected`、`menu`、`toolbar`、`tree`、`result`、`devices`、`properties`、`volumes`、`disks`、`service`、`key`、`message`、`policy`、`processes`、`performance`、`cpu`、`startup`、`settings`、`specs`、`edition`、`network`、`control`、`computer`、`join`、`welcome`、`membership`、`status`、`details`、`adapters`、`ipv4`、`ip`、`dns`、`sharing`、`security`、`principals`、`permissions`、`terminal`、`address`、`page` |
| `windows-server` | `2019` | `zh-CN`、`en-US` | `workspace`、`bar`、`navigation`、`quick-start`、`events`、`message`、`cards`、`wizard`、`steps`、`roles`、`description`、`menu`、`toolbar`、`tree`、`current`、`result`、`table`、`selected`、`policy-tabs`、`status`、`connections`、`actions`、`sites`、`site`、`bindings`、`documents`、`adapters`、`ipv4`、`ip`、`dns`、`tabs`、`sharing`、`security`、`principals`、`permissions` |
| `wireshark` | `default` | `zh-CN`、`en-US` | `workspace`、`toolbar`、`filter`、`status`、`list`、`details`、`bytes`、`selected-packet`、`selected-field` |
| `xinghuo` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`send-button`、`agent`、`library`、`library-tools`、`upload-button` |
| `xshell` | `5` | `zh-CN` | `workspace`、`left`、`right`、`left-terminal`、`right-terminal`、`left-tabs`、`right-tabs` |
| `yuanbao` | `default` | `zh-CN` | `workspace`、`sidebar`、`main`、`topbar`、`thread`、`composer`、`draft`、`tools`、`model`、`search-button`、`send-button` |

## 渲染参数

以下字段用于 `snip render`。批量出图使用 `snip batch 清单.json`。

插件专属参数也可写成 `--插件ID.参数名`。批量清单使用 `插件ID.字段名`，字段名保留下划线。JSON 的 `qualified` 列出完整拼写，`plugins` 列出各插件的本地资源和共享组件版本。

- `InputOptions`　`--input`、`--text`、`--sql-file`、`--output`、`--output-dir`、`--lexer`、`--ansi`、`--plain-text`、`--grid`、`--structure`、`--messages`、`--mysql-table`、`--decode-escapes`
- `StyleOptions`　`--theme`、`--app`、`--view`、`--font`、`--font-size`、`--line-gap`、`--max-columns`、`--split-lines`、`--line-numbers`、`--tab-size`、`--scale`、`--dpi`、`--ui-os`
- `WindowOptions`　`--frame`、`--width`、`--tabs`、`--active-tab`、`--ui-version`、`--locale`、`--ui-scale`、`--region`、`--annotations`
- `TerminalOptions`　`--os`、`--command`、`--shell`、`--username`、`--hostname`、`--cwd`、`--rows`、`--box`
- `XshellOptions`　`--right-input`、`--right-text`、`--clock`、`--right-tabs`、`--right-active-tab`、`--focus`、`--split`、`--right-box`
- `DatabaseOptions`　`--layout`、`--result`、`--select-cell`、`--active-result`、`--connection`、`--database`、`--tables`、`--highlight-lines`、`--catalog-file`、`--record`
- `JavaOptions`　`--editor-input`、`--editor-text`、`--run-name`、`--project`、`--project-tree`、`--current-line`、`--breakpoints`、`--variable`
- `NotebookOptions`　`--cells`、`--active-cell`、`--split-cells`、`--notebook-name`、`--execution-count`、`--cell-output`
- `PacketOptions`　`--packet-number`、`--packet-field`
- `MachineOptions`　`--vm-name`、`--vm-device`
- `NetworkOptions`　`--node`、`--panel`、`--icon-color`、`--show-ports`
- `ClusterOptions`　`--job-id`、`--stage-id`、`--query-id`
- `PythonOptions`　`--interpreter`
- `KeilOptions`　`--register`、`--memory`
- `JianyingOptions`　`--playhead`
