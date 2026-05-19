# Chunking Rules

## Trust Policy

Chunking must preserve the evidence needed by `docs/retrieval-truth-policy.md`:
source page, vehicle applicability, document type, source priority, units,
warnings, and procedure preconditions.

汽修资料切分必须围绕“修理工查找答案”设计。普通固定字数切分会破坏维修步骤、表格参数、电路图和故障码上下文。

## Common Metadata

每个 chunk 都必须尽可能补齐这些字段：

```json
{
  "brand": "BMW",
  "year": "2020",
  "model": "X5",
  "engine": "B48",
  "system": "engine",
  "subsystem": "lubrication",
  "doc_type": "repair_manual",
  "source_file": "BMW_X5_2020_Service_Manual.pdf",
  "page_start": 42,
  "page_end": 43,
  "section_title": "Engine oil service",
  "chunk_type": "fluid_spec | torque_spec | procedure | fault_code | warning | wiring",
  "language": "zh-CN"
}
```

## Chunk Types

### Procedure

维修步骤必须保持完整工序：

- 不拆散安全提示、所需工具、拆卸步骤、安装步骤、检查步骤
- 单个步骤过长时，使用父子 chunk
- 子 chunk 保留父标题、适用范围和前置条件

### Fluid Specification

油液、容量和规格必须独立成 chunk：

- 保留原始单位和原始数值
- 保留适用车型、年份、发动机、市场和系统
- 不把容量和操作步骤混在同一答案依据里

### Torque Specification

扭矩是高风险答案类型，必须独立成 chunk：

- 保留扭矩值、单位、部件名和拧紧条件
- 保留一次性螺栓、角度拧紧、安全提示等上下文
- 不能把相邻部件的扭矩混入同一 chunk

### Specification Table

参数表按“表格行 + 表头上下文”切分：

- 每个 chunk 必须包含单位
- 必须保留适用车型、发动机、年份
- 多单位并存时保留原始单位和换算单位

### Warning

安全警告必须保留为独立或随步骤绑定的 chunk：

- 不丢失高温、高压、高压电、气囊、制动、转向等风险说明
- 后续 verification 应把 warning 作为高风险证据处理

### Fault Code

故障码按 DTC 单元切分：

- 故障码
- 中文/英文描述
- 可能原因
- 检查步骤
- 相关系统
- 适用车型和年份

### System Diagram

系统框图、控制框图和模块关系图优先按整页保留：

- 页码/图号，例如 `AC-3`
- 中心模块，例如 `A/C ECU`
- 主要部件，例如传感器、继电器、电机、压缩机和网关
- 信号类型，例如 CAN线、硬线、驱动信号和反馈信号

第一版先保存整页文本、页码和规则提取的部件/信号提示，后续再增加视觉区域和坐标理解。

### Wiring Diagram

电路图不能只靠 OCR 文本：

- 图号
- 模块名
- 插头编号
- 针脚号
- 线色
- 保险丝/继电器编号
- 页码和坐标区域

第一版可以先保存 OCR 文本和图号，后续增加视觉理解。

### Maintenance Schedule

保养计划按项目切分：

- 保养项目
- 里程/时间周期
- 适用车型
- 油液规格
- 更换量
- 注意事项

### Parts Catalog

零件资料按零件号或总成切分：

- 零件号
- 零件名称
- 总成层级
- 适用车型/年份
- 替代件关系

## Parent-Child Strategy

长章节使用父子结构：

- 父 chunk 保存章节背景和适用范围
- 子 chunk 用于精确召回
- 回答时可带上父 chunk 提供上下文

## Bad Chunk Smells

以下情况需要进入评测或人工检查：

- chunk 没有来源页码
- 参数值没有单位
- 只包含表格中间行，没有表头
- 步骤被切断，缺少前置条件
- 同一 chunk 混入多个车型或多个发动机
- OCR 置信度低但直接入库

