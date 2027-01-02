import{P as l,Q as m,R as h,_ as s,c as r,k as c}from"./react-2WYGHGGJ.js";var i;var a=class extends s{constructor(e){super(e),this.removeGroupControls=r,this.removeListeners=r,this.controls=new h(e)}mount(){let{dragControls:e}=this.node.getProps();e&&(this.removeGroupControls=e.subscribe(this.controls)),this.removeListeners=this.controls.addListeners()||r;let{current:t}=this.node;i&&t?.contains(i.target)&&this.controls.press(i)}update(){let{dragControls:e,drag:t}=this.node.getProps(),{dragControls:u,drag:o}=this.node.prevProps||{};e!==u&&(this.removeGroupControls(),e&&(this.removeGroupControls=e.subscribe(this.controls))),o&&!t&&this.controls.stop(void 0,void 0,o)}unmount(){this.removeGroupControls(),this.removeListeners(),this.controls.isDragging||this.controls.endPanSession()}};var p=n=>(e,t)=>{n&&c.update(()=>n(e,t),!1,!0)},d=class extends s{onPointerDown(e){this.session=new m(e,this.createPanHandlers(),{transformPagePoint:this.node.getTransformPagePoint(),contextWindow:this.node.current?.ownerDocument.defaultView})}createPanHandlers(){let{onPanSessionStart:e,onPanStart:t,onPan:u,onPanEnd:o}=this.node.getProps();return{onSessionStart:p(e),onStart:p(t),onMove:p(u),onEnd:(f,P)=>{delete this.session,o&&c.postRender(()=>o(f,P))}}}mount(){this.removePointerDownListener=l(this.node.current,"pointerdown",e=>this.onPointerDown(e))}update(){this.session?.updateHandlers(this.createPanHandlers())}unmount(){this.removePointerDownListener(),this.session?.end()}};var y={pan:{Feature:d},drag:{Feature:a}};export{a,y as b};

/*
framer-motion 15.1.0 (MIT)
The MIT License (MIT)

Copyright (c) 2018 Framer B.V.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
