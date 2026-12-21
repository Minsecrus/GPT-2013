import { defineConfig } from 'vitepress'

const chapters = [
  { text: '第一章 十一月的南湖，与尚未诞生的词', link: '/chapters/1' },
  { text: '第二章 早八、白雾与第一场雪', link: '/chapters/2' },
  { text: '第三章 三好街、初代红米与落雪的南湖', link: '/chapters/3' },
  { text: '第四章 先锋网的夜灯', link: '/chapters/4' },
  { text: '第五章 八点整与三十七秒', link: '/chapters/5' },
  { text: '第六章 信息学馆四楼的铁观音', link: '/chapters/6' },
  { text: '第七章 内核心脏里的虚拟机', link: '/chapters/7' },
  { text: '第八章 浏览器里的白山黑水', link: '/chapters/8' },
  { text: '第九章 跨年夜的来信', link: '/chapters/9' },
  { text: '第十章 考场、草稿纸与蓝色的学生票', link: '/chapters/10' },
  { text: '第十一章 失血的心跳', link: '/chapters/11' },
  { text: '第十二章 给十八岁留一扇门', link: '/chapters/12' },
  { text: '第十三章 失序的锁，与兜里的风', link: '/chapters/13' },
  { text: '第十四章 图标亮了', link: '/chapters/14' },
  { text: '第十五章 二十四点六毫秒', link: '/chapters/15' },
  { text: '第十六章 七十六分的大学物理，与九十八分的内核', link: '/chapters/16' },
  { text: '第十七章 跨过浑河的校车，与吹飞的电容', link: '/chapters/17' },
  { text: '第十八章 雾凇点亮', link: '/chapters/18' },
  { text: '第十九章 槐花、奥创与四千八百点', link: '/chapters/19' },
  { text: '第二十章 五千一百七十八点，与第一颗星', link: '/chapters/20' },
  { text: '第二十一章 新本、旧友，与跨河而来的敲门声', link: '/chapters/21' },
  { text: '第二十二章 铁西车间里的第一声气吹', link: '/chapters/22' },
  { text: '第二十三章 306 孵化室，与第一笔分红', link: '/chapters/23' },
  { text: '第二十四章 建院日，与动态的图', link: '/chapters/24' },
  { text: '第二十五章 断桥雪、柳市灯，与二百七十一块六毛六', link: '/chapters/25' },
  { text: '第二十六章 第七十八手，与玻璃隔间里的蓝点', link: '/chapters/26' },
  { text: '第二十七章 四元式、紫金背影，与 C++14 的春天', link: '/chapters/27' },
  { text: '第二十八章 穿过拱廊的光，与装不下的房间', link: '/chapters/28' },
  { text: '第二十九章 永不到期的学生证，与夏夜岔路口', link: '/chapters/29' },
  { text: '第三十章 机器贴片、夏夜暴雨，走向大四', link: '/chapters/30' },
  { text: '第三十一章 摘掉耳机孔的秋天，与家门口的擂台', link: '/chapters/31' },
  { text: '第三十二章 珞瑜路的桂香，与一纸条款书', link: '/chapters/32' },
  { text: '第三十三章 紫铜母排、去离子水，与钢框窗外的初冬', link: '/chapters/33' },
  { text: '第三十四章 最后一张答卷，与多出来的一行字', link: '/chapters/34' },
  { text: '第三十五章 开春的水阀，与各自的轨道', link: '/chapters/35' },
  { text: '第三十六章 槐风、张量核心，与四四五端口的长夜', link: '/chapters/36' },
  { text: '第三十七章 收官的棋盘，与最后一场答辩', link: '/chapters/37' },
  { text: '第三十八章 最后一个诞生的词，与刘长春体育馆的告别', link: '/chapters/38' },
  { text: '第三十九章 伏天、亿元条款书，与不够用的 V100', link: '/chapters/39' },
  { text: '第四十章 雷雨两周年，与深靛青门后的咆哮', link: '/chapters/40' },
  { text: '第四十一章 零毫秒，与二〇二六年的第一杯热豆浆', link: '/chapters/41' }
]

const settings = [
  { text: '作品概览', link: '/setting/overview' },
  { text: '人物', link: '/setting/characters' },
  { text: '金手指与硬件', link: '/setting/golden-finger' },
  { text: '项目与组织', link: '/setting/projects-and-orgs' },
  { text: '地点', link: '/setting/locations' },
  { text: '时间线', link: '/setting/timeline' }
]

export default defineConfig({
  lang: 'zh-CN',
  title: 'GPT-2013',
  description: '',
  base: '/GPT-2013/',
  cleanUrls: true,
  lastUpdated: false,
  srcExclude: ['README.md', 'LICENSE'],
  themeConfig: {
    siteTitle: 'GPT-2013',
    nav: [
      { text: '正文', link: '/chapters/1', activeMatch: '^/chapters/' },
      { text: '设定', link: '/setting/overview', activeMatch: '^/setting/' }
    ],
    sidebar: {
      '/chapters/': [{ items: chapters }],
      '/setting/': [{ items: settings }]
    },
    aside: false,
    outline: false,
    docFooter: {
      prev: '上一页',
      next: '下一页'
    },
    darkModeSwitchLabel: '外观',
    sidebarMenuLabel: '目录',
    returnToTopLabel: '回到顶部'
  }
})
