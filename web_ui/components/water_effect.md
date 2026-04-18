组件使用文档：流体融合动画 (Fluid Metaball Animation)
1. 组件核心用途
这是一个纯粹的视觉驱动型 SVG 动态特效组件。它的底层结构是多个带有圆形关节和线条的嵌套“机械臂”，但通过应用特定的 SVG 滤镜（Metaball 效应），将这些几何图形的运动转化为类似水滴或液体的粘连、融合与断裂效果。在实际业务中，这种组件通常用于页面的全局 Loading 动画、状态过渡遮罩或引人注目的背景装饰。

2. 物理特征与视觉动态
运动逻辑：组件包含多个层级嵌套的组 (arm, arm1, arm2, arm3)。每个层级都在不同的变换原点 (transform-origin) 上，以不同的周期时长（11秒至31秒不等）执行带有缓动效果 (ease-in-out) 的无限旋转动画。

视觉渲染：基础颜色设定为一种柔和的半透明蓝色 (rgba(122, 164, 186, 1))。

流体成因：通过 <filter id="metaball">，首先使用 feGaussianBlur 对图形进行极强的模糊处理 (stdDeviation="17")，紧接着用 feColorMatrix 提高 Alpha 通道的对比度。这种技术组合削去了原本锋利的边缘，使靠近的元素在视觉上产生液态融合现象。

## HTML
<svg viewBox="0 0 500 500">
  <g class="arm">
    <line class="segment" x1="250" y1="250" x2="300" y2="250"></line>
    <circle class="joint" cx="250" cy="250" r="64"></circle>
    <g class="arm1">
      <line class="segment" x1="300" y1="250" x2="400" y2="250"></line>
      <circle class="joint" cx="300" cy="250" r="30"></circle>
      <g class="arm2">
        <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
        <circle class="joint" cx="400" cy="250" r="24"></circle>
        <g class="arm3">
          <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
          <circle class="joint" cx="490" cy="250" r="16"></circle>
        </g>
      </g>
      <g class="arm1">
        <line class="segment" x1="300" y1="250" x2="400" y2="250"></line>
        <circle class="joint" cx="300" cy="250" r="30"></circle>
        <g class="arm2">
          <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
          <circle class="joint" cx="400" cy="250" r="8"></circle>
          <g class="arm3">
            <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
            <circle class="joint" cx="490" cy="250" r="8"></circle>
          </g>
          <g class="arm2">
            <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
            <circle class="joint" cx="400" cy="250" r="8"></circle>
            <g class="arm3">
              <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
              <circle class="joint" cx="490" cy="250" r="8"></circle>
            </g>
          </g>
        </g>
      </g>
    </g>
  </g>
  <g id="mir" class="arm">
    <line class="segment" x1="250" y1="250" x2="300" y2="250"></line>
    <circle class="joint" cx="250" cy="250" r="64"></circle>
    <g class="arm1">
      <line class="segment" x1="300" y1="250" x2="400" y2="250"></line>
      <circle class="joint" cx="300" cy="250" r="30"></circle>
      <g class="arm2">
        <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
        <circle class="joint" cx="400" cy="250" r="24"></circle>
        <g class="arm3">
          <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
          <circle class="joint" cx="490" cy="250" r="16"></circle>
        </g>
      </g>
      <g class="arm1">
        <line class="segment" x1="300" y1="250" x2="400" y2="250"></line>
        <circle class="joint" cx="300" cy="250" r="30"></circle>
        <g class="arm2">
          <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
          <circle class="joint" cx="400" cy="250" r="8"></circle>
          <g class="arm3">
            <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
            <circle class="joint" cx="490" cy="250" r="8"></circle>
          </g>
          <g class="arm2">
            <line class="segment" x1="400" y1="250" x2="490" y2="250"></line>
            <circle class="joint" cx="400" cy="250" r="8"></circle>
            <g class="arm3">
              <line class="segment" x1="490" y1="250" x2="550" y2="250"></line>
              <circle class="joint" cx="490" cy="250" r="8"></circle>
            </g>
          </g>
        </g>
      </g>
    </g>
  </g>
  <filter id="metaball">
    <feGaussianBlur
      in="SourceGraphic"
      stdDeviation="17"
      result="blur"
    ></feGaussianBlur>
    <feColorMatrix
      in="blur"
      mode="matrix"
      values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 100 -7"
      result="fluid"
    ></feColorMatrix>
    <feComposite in="SourceGraphic" in2="fluid" operator="atop"></feComposite>
  </filter>
</svg>

## CSS
.segment {
  stroke: rgba(0, 0, 0, 0);
  stroke-width: 10;
  stroke-linecap: round;
}

.joint {
  fill: rgba(122, 164, 186, 1);
  stroke-width: 5px;
}

#mir {
  scale: -0.25;
}

/* Animate first arm segment rotation */
.arm {
  filter: url("#metaball");
  scale: 0.25;
  transform-origin: 250px 250px;
  animation: rotate 31s ease-in-out infinite;
}

@keyframes rotate {
  0% {
    transform: rotate(-90deg);
  }
  25% {
    transform: rotate(360deg);
  }
  50% {
    transform: rotate(90deg);
  }
  75% {
    transform: rotate(-360deg);
  }
  100% {
    transform: rotate(-90deg);
  }
}

/* Animate second arm segment relative to elbow */
.arm1 {
  transform-origin: 300px 200px;
  animation: rotate 23s ease-in-out infinite;
}

.arm2 {
  transform-origin: 400px 200px;
  animation: rotate 17s ease-in-out infinite;
}

.arm3 {
  transform-origin: 490px 200px;
  animation: rotate 11s ease-in-out infinite;
}
