# 组件：录音状态指示器 (Recording Spinner)

## 物理特征与视觉效果
这是一个由多个方块组成的 3D 旋转动画特效。默认颜色为带有透明度的蓝色 (`rgba(0,77,255,0.2)`)，带有蓝色实线边框。整体尺寸为 44px * 44px。

## 交互逻辑与状态要求
此组件用于替代原版 UI 中左上角的“就绪/录音中/处理中”文本和原点指示器。
- **停止状态 (Idle/Processing)**：当没有录音时，该动画必须停止旋转（需要通过 JavaScript 移除或暂停 `animation` 属性）。
- **录音状态 (Recording)**：当用户触发录音时，方块开始旋转。

## HTML 代码
```html
<div class="spinner">
  <div></div>
  <div></div>
  <div></div>
  <div></div>
  <div></div>
  <div></div>
</div>


## CSS 代码
CSS
.spinner {
 width: 44px;
 height: 44px;
 animation: spinner-y0fdc1 2s infinite ease;
 transform-style: preserve-3d;
}

.spinner > div {
 background-color: rgba(0,77,255,0.2);
 height: 100%;
 position: absolute;
 width: 100%;
 border: 2px solid #004dff;
}

.spinner div:nth-of-type(1) {
 transform: translateZ(-22px) rotateY(180deg);
}

.spinner div:nth-of-type(2) {
 transform: rotateY(-270deg) translateX(50%);
 transform-origin: top right;
}

.spinner div:nth-of-type(3) {
 transform: rotateY(270deg) translateX(-50%);
 transform-origin: center left;
}

.spinner div:nth-of-type(4) {
 transform: rotateX(90deg) translateY(-50%);
 transform-origin: top center;
}

.spinner div:nth-of-type(5) {
 transform: rotateX(-90deg) translateY(50%);
 transform-origin: bottom center;
}

.spinner div:nth-of-type(6) {
 transform: translateZ(22px);
}

@keyframes spinner-y0fdc1 {
 0% {
  transform: rotate(45deg) rotateX(-25deg) rotateY(25deg);
 }

 50% {
  transform: rotate(45deg) rotateX(-385deg) rotateY(25deg);
 }

 100% {
  transform: rotate(45deg) rotateX(-385deg) rotateY(385deg);
 }
}