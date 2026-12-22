(() => {
  document.documentElement.lang='en';
  const labels={
    '搜索':'Search','支持':'Support','联系销售人员':'Contact Sales','申请演示':'Request a Demo','产品':'Products','解决方案':'Solutions','资源':'Resources','套餐和定价':'Plans & Pricing','安排':'Schedule','加入':'Join','主持':'Host','Web应用':'Web App',
    '主页':'Home','会议':'Meetings','录制文件':'Recordings','摘要':'Summaries','中心':'Hub','白板':'Whiteboards','笔记':'My Notes','剪辑':'Clips','文稿':'Paper','幻灯片':'Slides','任务':'Tasks','预约':'Scheduler','了解更多产品':'Discover More Products',
    '我的账户':'My account','管理员':'Admin','套餐和计费':'Plans and billing','套餐管理':'Plan Management','计费管理':'Billing Management','付款历史记录':'Payment History','用户管理':'User Management','账户管理':'Account Management','账户信息':'Account Profile','报告':'Reports','高级':'Advanced','个人信息':'Profile','设置':'Settings','退出登录':'Sign Out','语言':'Language','货币':'Currency','关于':'About','下载':'Download','销售':'Sales','隐私权和法律策略':'Privacy & Legal Policies'
  };
  for (const container of document.querySelectorAll('.portal-header,.portal-side,.portal-footer,.join-footer')) {
    const walker=document.createTreeWalker(container,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode;
      const label=node.data.trim();
      if(Object.hasOwn(labels,label))node.data=node.data.replace(label,labels[label]);
    }
  }
  const heading=document.querySelector('main h1');
  if(heading)document.title=heading.textContent+' - Zoom';
})();
