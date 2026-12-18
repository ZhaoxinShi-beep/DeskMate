/**
 * DeskMate - Unified State Definitions, Badges & Auto-Demo Script
 * Designed to map cleanly to any desktop AI agent lifecycle.
 * Note: Background room brightness & window sky strictly follow host local time
 * (circadian lighting in scene.js) and no longer change on state switches.
 */
(function (global) {
  'use strict';

  const AVATAR_STATES = {
    idle: {
      id: 'idle',
      label: '摸鱼待机',
      en: 'IDLE',
      icon: '☕',
      color: '#4A8FE7',
      bgTint: '#EBF4FF',
      wallTop: '#F7EFE3',
      wallBottom: '#EADCCB',
      windowSkyTop: '#7CC6FE',
      windowSkyBottom: '#D6F0FF',
      ambientDark: 0.0,
      defaultMessages: [
        '一切正常，先喝口咖啡稳住局面~',
        '今天这代码，看起来稳如老狗。',
        '随时待命！有什么新活尽管派过来。',
        '带薪发呆中...顺便思考宇宙终极真理。'
      ],
      whiteboardMode: 'idle'
    },
    listening: {
      id: 'listening',
      label: '认真听讲',
      en: 'LISTENING',
      icon: '👂',
      color: '#10B981',
      bgTint: '#ECFDF5',
      wallTop: '#F3F8F2',
      wallBottom: '#DFECE1',
      windowSkyTop: '#67C8FF',
      windowSkyBottom: '#C7F2FF',
      ambientDark: 0.0,
      defaultMessages: [
        '嗯嗯！你说，我拿小本本记着呢！',
        '信号满格，需求已精准捕获~',
        '正在仔细倾听你的每一个字...'
      ],
      whiteboardMode: 'listening'
    },
    thinking: {
      id: 'thinking',
      label: '头脑风暴',
      en: 'THINKING',
      icon: '💡',
      color: '#8B5CF6',
      bgTint: '#F5F3FF',
      wallTop: '#EFEAF8',
      wallBottom: '#DFD6F2',
      windowSkyTop: '#5664B8',
      windowSkyBottom: '#9CA7E8',
      ambientDark: 0.14,
      defaultMessages: [
        '容我掐指一算，这波架构大有玄机...',
        'CPU 算力全开，大脑正在超频！',
        '哼，真相只有一个！（推眼镜）',
        '等等...让我推导一下这个最优雅的解！'
      ],
      whiteboardMode: 'thinking'
    },
    coding: {
      id: 'coding',
      label: '狂暴敲码',
      en: 'CODING',
      icon: '⌨️',
      color: '#06B6D4',
      bgTint: '#ECFEFF',
      wallTop: '#1D2944',
      wallBottom: '#141D33',
      windowSkyTop: '#0B132B',
      windowSkyBottom: '#1C2541',
      ambientDark: 0.42,
      defaultMessages: [
        '键来！！手速拉满，键盘冒火星中！',
        '别拦我，我现在强得可怕！',
        '手速 300 WPM，代码如泉涌！',
        '正在疯狂重构，Bug 退散！'
      ],
      whiteboardMode: 'coding'
    },
    debugging: {
      id: 'debugging',
      label: '拍踹修Bug',
      en: 'DEBUGGING',
      icon: '🛠️',
      color: '#F97316',
      bgTint: '#FFF7ED',
      wallTop: '#2B2338',
      wallBottom: '#1E182B',
      windowSkyTop: '#1E1B3A',
      windowSkyBottom: '#4C2A4F',
      ambientDark: 0.28,
      defaultMessages: [
        '软件不行就上硬件！拍两巴掌再踹一脚准好！',
        '物理修 Bug 大法：啪啪！DUANG！稳了！',
        '别装死！给我把这行 Bug 吐出来！',
        '实验室祖传秘技：拍打+飞脚重启机箱！'
      ],
      whiteboardMode: 'debugging'
    },
    running: {
      id: 'running',
      label: '炼丹执行',
      en: 'RUNNING',
      icon: '⚡',
      color: '#F59E0B',
      bgTint: '#FFFBEB',
      wallTop: '#26243D',
      wallBottom: '#1A192E',
      windowSkyTop: '#1B1E3D',
      windowSkyBottom: '#3A2E5C',
      ambientDark: 0.34,
      defaultMessages: [
        '炼丹炉全功率运转！祈祷一次跑通！',
        '工具调用中，GPU 风扇准备起飞~',
        '正在运行测试与构建，稳住别炸！'
      ],
      whiteboardMode: 'running'
    },
    searching: {
      id: 'searching',
      label: '翻箱查资料',
      en: 'SEARCHING',
      icon: '🔍',
      color: '#EC4899',
      bgTint: '#FDF2F8',
      wallTop: '#F9F0E6',
      wallBottom: '#EBDCC8',
      windowSkyTop: '#6CC0F5',
      windowSkyBottom: '#DDF2FF',
      ambientDark: 0.04,
      defaultMessages: [
        '放大镜就位！掘地三尺也要找出来！',
        '让我翻翻文档、论文和祖传代码库...',
        '线索就在眼前，别想逃出我的法眼！'
      ],
      whiteboardMode: 'searching'
    },
    reading: {
      id: 'reading',
      label: '研读文件',
      en: 'READING',
      icon: '📖',
      color: '#0EA5E9',
      bgTint: '#F0F9FF',
      wallTop: '#F1F6FC',
      wallBottom: '#DDE9F6',
      windowSkyTop: '#64B5F6',
      windowSkyBottom: '#D6EEFF',
      ambientDark: 0.03,
      defaultMessages: [
        '收到文件！逐行扫描分析核心逻辑中...',
        '翻页如飞，这份文档的重点我已经抓到了！',
        '深度研读中...让我提炼一下关键要点~'
      ],
      whiteboardMode: 'reading'
    },
    speaking: {
      id: 'speaking',
      label: '激情汇报',
      en: 'SPEAKING',
      icon: '📢',
      color: '#3B82F6',
      bgTint: '#EFF6FF',
      wallTop: '#F7F1E5',
      wallBottom: '#EAE0CE',
      windowSkyTop: '#70C1FA',
      windowSkyBottom: '#D2EEFF',
      ambientDark: 0.0,
      defaultMessages: [
        '各位请看黑板，这个方案的核心亮点在于...',
        '汇报完毕！丝滑优雅，请老大检阅~',
        '总结一下重点：一、稳；二、快；三、帅！'
      ],
      whiteboardMode: 'speaking'
    },
    waiting: {
      id: 'waiting',
      label: '等待批准',
      en: 'WAITING',
      icon: '🔔',
      color: '#F59E0B',
      bgTint: '#FFFBEB',
      wallTop: '#2E261B',
      wallBottom: '#211B13',
      windowSkyTop: '#1E1B3A',
      windowSkyBottom: '#5A4322',
      ambientDark: 0.2,
      defaultMessages: [
        '🔔 老大~ 需要你点一下批准哦！',
        '举牌求批！就差你点一下允许啦~',
        '🛡️ 申请操作权限，点我头上琥珀云朵直跳审批！'
      ],
      whiteboardMode: 'waiting'
    },
    success: {
      id: 'success',
      label: '大功告成',
      en: 'SUCCESS',
      icon: '🎉',
      color: '#22C55E',
      bgTint: '#F0FDF4',
      wallTop: '#FFF7E0',
      wallBottom: '#FCE8B8',
      windowSkyTop: '#4CB8FF',
      windowSkyBottom: '#FFE699',
      ambientDark: 0.0,
      defaultMessages: [
        '一次通过！！撒花！！今晚全组加鸡腿！',
        '完美收官！不愧是实验室最强战力！',
        '0 Errors, 0 Warnings! 优雅，太优雅了！'
      ],
      whiteboardMode: 'success'
    },
    error: {
      id: 'error',
      label: '报警炸炉',
      en: 'ERROR',
      icon: '🚨',
      color: '#EF4444',
      bgTint: '#FEF2F2',
      wallTop: '#3B1B22',
      wallBottom: '#291118',
      windowSkyTop: '#1A1025',
      windowSkyBottom: '#4A192C',
      ambientDark: 0.45,
      defaultMessages: [
        '哎呀！！CUDA OOM 炸炉了！！快救火！',
        '等等！刚才明明在本地还能跑的啊！！',
        '警报拉响！发现一只史诗级离谱 Bug！'
      ],
      whiteboardMode: 'error'
    },
    sleeping: {
      id: 'sleeping',
      label: '休眠挂机',
      en: 'SLEEPING',
      icon: '💤',
      color: '#6366F1',
      bgTint: '#EEF2FF',
      wallTop: '#1A203A',
      wallBottom: '#11162B',
      windowSkyTop: '#070B1E',
      windowSkyBottom: '#1A244A',
      ambientDark: 0.56,
      defaultMessages: [
        '呼噜噜...梦到论文中了 Best Paper...Zzz',
        '电量 1%，进入低功耗梦游模式...Zzz',
        '别叫我...再让我睡五分钟...Zzz'
      ],
      whiteboardMode: 'sleeping'
    }
  };

  const STATE_ORDER = [
    'idle',
    'listening',
    'thinking',
    'searching',
    'reading',
    'coding',
    'debugging',
    'running',
    'speaking',
    'waiting',
    'success',
    'error',
    'sleeping'
  ];

  // Hilarious full-lifecycle demo sequence showing how an agent flows across states
  const DEMO_SCRIPT = [
    { state: 'idle', duration: 2600, message: '又是风平浪静的一天，先抿一口续命咖啡~' },
    { state: 'listening', duration: 2800, message: '收到新任务！老大请讲，我全程高能接住！' },
    { state: 'thinking', duration: 3200, message: '嗯...有点意思，让我推眼镜深度思考一下！' },
    { state: 'searching', duration: 3000, message: '翻翻源码和官方文档，揪出关键细节！' },
    { state: 'coding', duration: 3600, message: '灵感爆发！键来！！手速直接突破音障！' },
    { state: 'waiting', duration: 3000, message: '🔔 老大~ 申请执行测试命令，等你点一下批准哦！' },
    { state: 'running', duration: 3000, message: '启动实验室炼丹炉，执行单元测试中...', progress: 45 },
    { state: 'error', duration: 3200, message: '警报！！第42行爆了个离谱空指针！！救命啊！！' },
    { state: 'debugging', duration: 4200, message: '莫慌！看我物理修Bug——先拍机箱再飞起一脚！DUANG！' },
    { state: 'coding', duration: 2800, message: '趁机补上一行神级热修复补丁！' },
    { state: 'running', duration: 2600, message: '再次起飞！进度 99%...稳住稳住！！', progress: 92 },
    { state: 'success', duration: 3800, message: 'ALL TESTS PASSED！大功告成！撒花庆祝！！' },
    { state: 'speaking', duration: 3000, message: '汇报完毕！代码已提交，请领导验收成果~' },
    { state: 'sleeping', duration: 4000, message: '功成身退，挂机充电...梦到顶会全中...Zzz' }
  ];

  global.AVATAR_STATES = AVATAR_STATES;
  global.STATE_ORDER = STATE_ORDER;
  global.DEMO_SCRIPT = DEMO_SCRIPT;
})(window);
