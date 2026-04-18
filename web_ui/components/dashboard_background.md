# 组件：详情页背景 (Dashboard Topographic Background)

## 物理特征与视觉效果
这是一个利用 SVG 滤镜 (`feTurbulence` 和 `feDiffuseLighting`) 生成的动态等高线/柏林噪声图案。颜色基调为深灰青色 (`rgb(52, 65, 73)`) 配合漫反射光照。

## 交互逻辑与状态要求
此组件专门用作“统计仪表盘/详情页”（即点击小人头像后弹出的窗口）的底层背景。
- 尺寸需要设置充满整个容器 (`width: 100%; height: 100%`)。
- 需要置于底层 (`z-index` 极低)，不能遮挡上方的图表、履带窗和模型切换按钮。
- 未来需要预留可通过 JS 控制 CSS 变量或滤镜参数来实现动态漂移或呼吸效果的接口。

## HTML 代码
```html
<div class="island"></div>
<div class="islandt"></div>
<div class="hatch"></div>

<svg height="0" width="0">
  <filter id="octave1">
    <feTurbulence type="fractalNoise" baseFrequency="0.0004" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0008" numOctaves="8" seed="4" result="o2"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0001" numOctaves="8" seed="4" result="o3"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0018" numOctaves="8" seed="4" result="o4"></feTurbulence>

    <feMerge result="finalIsland">
      <feMergeNode in="o1"></feMergeNode>
      <feMergeNode in="o3"></feMergeNode>
      <feMergeNode in="o1"></feMergeNode>
      <feMergeNode in="o3"></feMergeNode>
    </feMerge>

    <feGaussianBlur in="finalIsland" stdDeviation="5" result="noiseo"></feGaussianBlur>

    <feTurbulence type="fractalNoise" baseFrequency="0.0008" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0016" numOctaves="8" seed="4" result="o2"></feTurbulence>

    <feMerge result="noiseo">
      <feMergeNode in="o2"></feMergeNode>
      <feMergeNode in="o4"></feMergeNode>
      <feMergeNode in="noiseo"></feMergeNode>
    </feMerge>

    <feGaussianBlur in="noiseo" stdDeviation="5" result="noiseo"></feGaussianBlur>

    <feTurbulence type="fractalNoise" baseFrequency="0.0016" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.002" numOctaves="8" seed="4" result="o2"></feTurbulence>

    <feMerge result="noiseo">
      <feMergeNode in="o1"></feMergeNode>
      <feMergeNode in="o1"></feMergeNode>
      <feMergeNode in="noiseo"></feMergeNode>
    </feMerge>

    <feGaussianBlur in="noiseo" stdDeviation="5" result="noiseo"></feGaussianBlur>

    <feDiffuseLighting in="noiseo" surfaceScale="12" diffuseConstant="1" lighting-color="#d7bb98" result="lit">
      <feDistantLight azimuth="90" elevation=""></feDistantLight>
    </feDiffuseLighting>

    <feBlend in="lit" in2="SourceGraphic" mode="normal"></feBlend>
  </filter>

  <filter id="octave2">
    <feTurbulence type="fractalNoise" baseFrequency="0.0004" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0008" numOctaves="8" seed="4" result="o2"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0001" numOctaves="8" seed="4" result="o3"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0018" numOctaves="8" seed="4" result="o4"></feTurbulence>
    <feMerge result="finalIsland"><feMergeNode in="o1"></feMergeNode><feMergeNode in="o3"></feMergeNode><feMergeNode in="o1"></feMergeNode><feMergeNode in="o3"></feMergeNode></feMerge>
    <feGaussianBlur in="finalIsland" stdDeviation="5" result="noiseo"></feGaussianBlur>
    <feTurbulence type="fractalNoise" baseFrequency="0.0008" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.0016" numOctaves="8" seed="4" result="o2"></feTurbulence>
    <feMerge result="noiseo"><feMergeNode in="o2"></feMergeNode><feMergeNode in="o4"></feMergeNode><feMergeNode in="noiseo"></feMergeNode></feMerge>
    <feGaussianBlur in="noiseo" stdDeviation="5" result="noiseo"></feGaussianBlur>
    <feTurbulence type="fractalNoise" baseFrequency="0.0016" numOctaves="8" seed="4" result="o1"></feTurbulence>
    <feTurbulence type="fractalNoise" baseFrequency="0.002" numOctaves="8" seed="4" result="o2"></feTurbulence>
    <feMerge result="noiseo"><feMergeNode in="o1"></feMergeNode><feMergeNode in="o1"></feMergeNode><feMergeNode in="noiseo"></feMergeNode></feMerge>
    <feGaussianBlur in="noiseo" stdDeviation="5" result="noiseo"></feGaussianBlur>
    <feDiffuseLighting in="noiseo" surfaceScale="12" diffuseConstant="1" lighting-color="#d1bf96" result="lit">
      <feDistantLight azimuth="-90" elevation=""></feDistantLight>
    </feDiffuseLighting>
    <feBlend in="lit" in2="SourceGraphic" mode="normal"></feBlend>
  </filter>
</svg>


## CSS 代码

```css
.island {
  position: absolute;
  opacity: 0.65;
  width: 100%;
  height: 100%;
  transform: scale(1);
  background: rgb(52, 65, 73);
  filter: url(#octave1) brightness(20) contrast(1);
}

.islandt {
  position: absolute;
  opacity: 0.5;
  width: 100%;
  height: 100%;
  transform: scale(1);
  background: rgb(52, 65, 73);
  filter: url(#octave2) brightness(20) contrast(1);
}