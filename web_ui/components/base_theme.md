# 基础样式库：新粗野主义 (Base Theme: Neo-Brutalism)

## 物理特征与视觉效果
这是一种名为“新粗野主义”的 UI 风格。核心特征包括：
- 暗色背景 (`#111`)。
- 高对比度的白色实线边框 (`border: 2px solid #fefefe`)。
- 不做模糊处理的硬阴影 (`box-shadow: 4px 4px #fefefe`)。
- 点击按钮时，按钮会向右下角位移并取消阴影，形成物理按压的视觉反馈 (`transform: translate(3px, 3px); box-shadow: 0px 0px`)。

## 交互逻辑与状态要求
此组件不代表某个特定的控件（忽略 HTML 中的 email 和 password 输入框），它是整个重构后 Web UI 的**全局设计语言**。
- AI 在编写任务列表项 (`task item`)、重生成按钮 (`REROLL`)、模型切换按钮等组件时，必须复用此 CSS 中的变量（如 `--bg-color`, `--main-color`）和边框、硬阴影、点击反馈机制。
- 圆角应保持统一的轻微弧度 (`border-radius: 5px`)。

## 参考 HTML 代码 (仅作结构化参考，勿直接作为业务逻辑使用)
```html
<form class="form">
  <div class="title">Welcome,<br><span>sign up to continue</span></div>
  <input class="input" name="email" placeholder="Email" type="email">
  <input class="input" name="password" placeholder="Password" type="password">
  <div class="login-with">
    <div class="button-log"></div>
    <div class="button-log">ICON</div>
  </div>
  <button class="button-confirm">Let`s go →</button>
</form>


##参考 CSS 代码 (重点提取风格属性)
CSS
.form {
  --input-focus: #2d8cf0;
  --font-color: #fefefe;
  --font-color-sub: #7e7e7e;
  --bg-color: #111;
  --main-color: #fefefe;
  padding: 20px;
  background: var(--bg-color);
  /* ...其他布局属性... */
  border-radius: 5px;
  border: 2px solid var(--main-color);
  box-shadow: 4px 4px var(--main-color);
}

.input, .button-confirm {
  border-radius: 5px;
  border: 2px solid var(--main-color);
  background-color: var(--bg-color);
  box-shadow: 4px 4px var(--main-color);
  color: var(--font-color);
}

.button-log {
  cursor: pointer;
  border-radius: 100%;
  border: 2px solid var(--main-color);
  background-color: var(--bg-color);
  box-shadow: 4px 4px var(--main-color);
  color: var(--font-color);
}

.button-log:active, .button-confirm:active {
  box-shadow: 0px 0px var(--main-color);
  transform: translate(3px, 3px);
}