import{a as m,b as k}from"./react-ABK2LKRD.js";import{H as c,J as h,k as l}from"./react-2WYGHGGJ.js";import{c as a}from"./react-CDWD3IUG.js";var L=a(k(),1);var d=a(m(),1);var u=a(m(),1);var y=a(m(),1),x=(0,y.createContext)(null);function C(e=!0){let t=(0,u.useContext)(x);if(t===null)return[!0,null];let{isPresent:s,onExitComplete:n,register:r}=t,o=(0,u.useId)();(0,u.useEffect)(()=>{if(e)return r(o)},[e]);let i=(0,u.useCallback)(()=>e&&n&&n(o),[o,n,e]);return!s&&n?[!1,i]:[!0]}var g=a(m(),1),v=(0,g.createContext)({});var P=a(m(),1),R=(0,P.createContext)({});var f=!1,T=({layout:e,layoutDependency:t,layoutAnchor:s})=>({layout:e,layoutDependency:t,layoutAnchor:s,animationType:typeof e=="string"?e:"both"}),G=(e,t)=>{let{snapshot:s}=e,n=e.getStack();n?.remove(e);let r=n?.lead;if(n?.prevLead===e&&r.resumeFrom===e&&(r.resumeFrom=r.currentAnimation=e.resumingFrom=void 0),e.options.layoutId=t,!t){e.needsShow=!0;return}return e.root.registerSharedNode(t,e),()=>{let{resumeFrom:o}=e;o?.isPresent!==!1&&e.getStack().members.includes(o)&&(o.hide(),e.resumeFrom=void 0,e.snapshot=s)}},S=({projection:e})=>e?.isMeasureOnly?void 0:e,p=class extends d.Component{componentDidMount(){this.attach()}attach(){let{visualElement:t,layoutGroup:s,switchLayoutGroup:n,layoutId:r}=this.props,o=S(t);h.hasEverUpdated=!0,o&&o!==this.node&&(this.node=o,s.group?.add(o),r&&n?.register?.(o),f&&o.root.didUpdate(),o.options.layoutId!==r&&G(o,r)?.(),o.addEventListener("animationComplete",()=>this.safeToRemove()),o.setOptions({...T(this.props),onExitComplete:()=>this.safeToRemove()}))}getSnapshotBeforeUpdate(t){let{layoutDependency:s,layoutId:n,drag:r,isPresent:o}=this.props;this.attach();let i=this.node;return i&&(i.isPresent=o,this.takeOver=t.layoutId!==n?(i.willUpdate(),G(i,n)):void 0,i.setOptions(T(this.props)),f=!0,r||t.layoutDependency!==s||s===void 0||t.isPresent!==o?i.willUpdate():this.safeToRemove(),t.isPresent!==o&&(o?i.promote():i.relegate()||l.postRender(()=>{i.getStack()?.members.length||this.safeToRemove()}))),null}componentDidUpdate(){let t=this.node;t&&(this.takeOver?.(),t.root.didUpdate(),c.postRender(()=>{!t.currentAnimation&&t.isLead()&&this.safeToRemove()}))}componentWillUnmount(){let{layoutGroup:t,switchLayoutGroup:s}=this.props,n=this.node;f=!0,n&&(n.scheduleCheckAfterUnmount(),t.group?.remove(n),s?.deregister?.(n),this.node=void 0)}safeToRemove(){this.props.safeToRemove?.()}render(){return null}};function B(e){let[t,s]=C(),n=(0,d.useContext)(v);return(0,L.jsx)(p,{...e,layoutGroup:n,switchLayoutGroup:(0,d.useContext)(R),isPresent:t,safeToRemove:s})}export{v as a,x as b,C as c,R as d,p as e,B as f};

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
