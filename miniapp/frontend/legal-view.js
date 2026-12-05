/* Shared legal document rendering: rebuild a small HTML allowlist as DOM nodes. */
window.renderLegal = function(container, document) {
  container.replaceChildren();
  if (!document.sanitized_html) { const pre=window.document.createElement('pre');pre.textContent=document.markdown??'';container.append(pre);return; }
  const parsed=new DOMParser().parseFromString(document.sanitized_html,'text/html');
  const allowed=new Set(['P','H1','H2','H3','H4','UL','OL','LI','STRONG','EM','CODE','PRE','BR','BLOCKQUOTE','HR','A']);
  function copy(node,parent) {
    if(node.nodeType===Node.TEXT_NODE){parent.append(window.document.createTextNode(node.textContent));return;}
    if(node.nodeType!==Node.ELEMENT_NODE||!allowed.has(node.tagName))return;
    const element=window.document.createElement(node.tagName.toLowerCase());
    if(node.tagName==='A'){
      try{const u=new URL(node.getAttribute('href'));if(!['https:','http:'].includes(u.protocol))return;element.href=u.href;element.rel='noopener noreferrer';element.target='_blank';}catch{return;}
    }
    for(const child of node.childNodes)copy(child,element);
    parent.append(element);
  }
  for(const node of parsed.body.childNodes)copy(node,container);
};
