/**
 * DeskMate · 12-Scene Interaction Backbone Registry & New Backdrops (v2.3)
 *
 * Each scene provides:
 *  - Custom foreground desk palette & material mood (replacing one-size-fits-all lab desk)
 *  - 3 bespoke interactive foreground props with hitboxes, idle micro-motion, and rich click/button reactions
 *  - Decoupled arm-reach choreography (works automatically with built-ins, v1 packs, AND v2 layered_2dof arms!)
 *  - 4 brand-new 60fps dynamic backdrops: magic-study, starry-camp, snow-onsen, cat-cafe
 */
(function (global) {
  'use strict';

  const W = 960;
  const H = 580;
  const INK = '#2F2530';

  function roundRect(ctx, x, y, w, h, r) {
    const rr = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  // ===========================================================================
  // 12-Scene Catalog & Exclusive Interaction Backbones
  // ===========================================================================

  const SCENE_BACKBONES = {
    'ai-lab': {
      id: 'ai-lab',
      name: 'AI 实验室',
      short: '实验室',
      icon: '🔬',
      tag: 'GPU炼丹',
      aura: '#2563eb',
      bg: 'linear-gradient(155deg, #ffffff 0%, #dbeafe 100%)',
      useLegacyDesk: true,
      desk: { top1: '#E8C699', top2: '#D5AA78', front: '#B58555', grain: 'rgba(110,68,30,0.22)' },
      props: [
        { id: 'duck', label: '拍小黄鸭', icon: '🦆', legacyReaction: 'duck' },
        { id: 'kick_rack', label: '踹机箱', icon: '🥾', legacyReaction: 'kick_rack' },
        { id: 'coffee', label: '喝续命咖', icon: '☕', legacyReaction: 'coffee' }
      ]
    },

    'cozy-dorm': {
      id: 'cozy-dorm',
      name: '深夜宿舍',
      short: '宿舍',
      icon: '🌙',
      tag: '暖灯黑胶',
      aura: '#f59e0b',
      bg: 'linear-gradient(155deg, #fffdf5 0%, #fef3c7 100%)',
      desk: { top1: '#DDB892', top2: '#C89F74', front: '#9C734B', grain: 'rgba(92,58,28,0.20)' },
      props: [
        {
          id: 'dorm_lamp', label: '猫耳夜灯', icon: '🐱', x: 292, y: 424, r: 34, armSide: 'left',
          anim: 'pat', sfx: 'pop', particle: 'stars', color: '#FDE047', floatText: '💡 暖光+',
          quips: ['啪嗒~ 猫耳小夜灯点亮！深夜写代码超有安全感~', '暖暖的氛围灯一开，灵感也跟着亮起来啦！']
        },
        {
          id: 'dorm_vinyl', label: '换黑胶', icon: '💿', x: 660, y: 426, r: 36, armSide: 'right',
          anim: 'spin', sfx: 'disco', particle: 'stars', color: '#F472B6', floatText: '🎵 Lo-Fi',
          quips: ['切一张 Lo-Fi HipHop 黑胶！敲码节奏直接丝滑起飞~', '滋滋...深夜专属学习歌单循环中 🎧']
        },
        {
          id: 'dorm_cocoa', label: '热可可', icon: '☕', x: 752, y: 430, r: 30, armSide: 'right',
          anim: 'sip', sfx: 'slurp', particle: 'hearts', color: '#FB7185', floatText: '+暖意',
          quips: ['吨吨~ 棉花糖热可可真香，熬夜电量瞬间回满！', '趁热抿一口可可，今晚绝不写 Bug~']
        }
      ]
    },

    'cyber-tokyo': {
      id: 'cyber-tokyo',
      name: '赛博东京',
      short: '赛博',
      icon: '🌆',
      tag: '霓虹骇客',
      aura: '#ec4899',
      bg: 'linear-gradient(155deg, #fff5fb 0%, #fce7f3 100%)',
      desk: { top1: '#272D45', top2: '#1B2034', front: '#111424', grain: 'rgba(56,189,248,0.22)', neonEdge: '#EC4899' },
      props: [
        {
          id: 'cyber_orb', label: '全息骇入', icon: '🌐', x: 294, y: 422, r: 36, armSide: 'left',
          anim: 'pat', sfx: 'thinking', particle: 'sparks', color: '#22D3EE', floatText: '⚡ SYNC!',
          quips: ['全息节点同步完成！赛博链路延迟 0.1ms！', '滴滴！已骇入灵感主干网，正在下载优雅架构~']
        },
        {
          id: 'cyber_soda', label: '霓虹汽水', icon: '🥤', x: 648, y: 424, r: 30, armSide: 'right',
          anim: 'sip', sfx: 'slurp', particle: 'sparks', color: '#F472B6', floatText: '+99 能量',
          quips: ['咔哒滋啦~ 冰镇赛博能量汽水！超频模式启动！', '咕嘟咕嘟，霓虹气泡直接提神醒脑！']
        },
        {
          id: 'cyber_drone', label: '迷你无人机', icon: '🛸', x: 764, y: 374, r: 36, armSide: 'right',
          anim: 'wave', sfx: 'chime', particle: 'stars', color: '#38BDF8', floatText: '🛸 BEEP!',
          quips: ['嗡嗡~ 迷你赛博无人机起飞巡逻，帮你扫描隐藏 Bug！', '无人机回报：前方代码区一切正常~']
        }
      ]
    },

    'zen-cafe': {
      id: 'zen-cafe',
      name: '海边咖啡馆',
      short: '咖啡馆',
      icon: '☕',
      tag: '招财甜点',
      aura: '#0ea5e9',
      bg: 'linear-gradient(155deg, #f5fcff 0%, #e0f2fe 100%)',
      desk: { top1: '#F3DFC1', top2: '#E4C69B', front: '#C29B6B', grain: 'rgba(130,90,48,0.18)' },
      props: [
        {
          id: 'cafe_maneki', label: '拍招财猫', icon: '🐱', x: 294, y: 420, r: 34, armSide: 'left',
          anim: 'pat', sfx: 'chime', particle: 'stars', color: '#FACC15', floatText: '🪙 好运+1',
          quips: ['喵呜~ 招财猫狂招小爪：今日 PR 秒过、Bug 全无！', '叮当~ 摸摸招财猫，灵感与好运一起滚滚来！']
        },
        {
          id: 'cafe_cake', label: '草莓蛋糕', icon: '🍰', x: 646, y: 428, r: 32, armSide: 'right',
          anim: 'sip', sfx: 'pet', particle: 'hearts', color: '#FB7185', floatText: '🍓 甜蜜!',
          quips: ['啊呜~ 现烤草莓奶油小蛋糕！幸福感瞬间拉满~', '工作再忙也要奖励自己一口海边甜点呀 🍰']
        },
        {
          id: 'cafe_chime', label: '海风风铃', icon: '🎐', x: 842, y: 204, r: 38, armSide: 'right',
          anim: 'wave', sfx: 'chime', particle: 'hearts', color: '#38BDF8', floatText: '🎐 叮铃~',
          quips: ['叮铃铃~ 听着海风吹响贝壳风铃，心情一下就静下来啦~', '海浪轻轻拍岸，这才是理想中的神仙工位！']
        }
      ]
    },

    'space-station': {
      id: 'space-station',
      name: '轨道空间站',
      short: '空间站',
      icon: '🚀',
      tag: '失重星图',
      aura: '#4f46e5',
      bg: 'linear-gradient(155deg, #f8f9ff 0%, #e0e7ff 100%)',
      desk: { top1: '#334155', top2: '#1E293B', front: '#0F172A', grain: 'rgba(148,163,184,0.20)', neonEdge: '#38BDF8' },
      props: [
        {
          id: 'space_globe', label: '转星图仪', icon: '🪐', x: 294, y: 418, r: 36, armSide: 'left',
          anim: 'spin', sfx: 'thinking', particle: 'stars', color: '#60A5FA', floatText: '🪐 ORBIT',
          quips: ['拨动全息星图！正在扫描第 42 号星域的最佳算法解~', '从近地轨道俯瞰地球，这点 Bug 简直渺小如尘埃！']
        },
        {
          id: 'space_drop', label: '接失重茶', icon: '💧', x: 652, y: 392, r: 32, armSide: 'right',
          anim: 'wave', sfx: 'pop', particle: 'stars', color: '#7DD3FC', floatText: '🫧 接住!',
          quips: ['啵~ 成功在失重舱里一口接住漂浮的抹茶水珠！', '零重力特技：空中接茶，滴水不洒！']
        },
        {
          id: 'space_core', label: '拍聚变炉', icon: '⚛️', x: 758, y: 422, r: 34, armSide: 'right',
          anim: 'pat', sfx: 'slap', particle: 'sparks', color: '#38BDF8', floatText: '⚡ 100%',
          quips: ['轻拍聚变反应核心！空间站算力稳定输出 100%！', '嗡——能源核心绿灯常亮，准备跃迁发版！']
        }
      ]
    },

    'bamboo-study': {
      id: 'bamboo-study',
      name: '竹林书房',
      short: '竹林',
      icon: '🎋',
      tag: '品茗挥毫',
      aura: '#10b981',
      bg: 'linear-gradient(155deg, #f5fdf9 0%, #d1fae5 100%)',
      desk: { top1: '#8D5B42', top2: '#6F422D', front: '#4E2D1E', grain: 'rgba(42,20,10,0.24)' },
      props: [
        {
          id: 'bamboo_tea', label: '功夫品茗', icon: '🍵', x: 296, y: 426, r: 34, armSide: 'left',
          anim: 'sip', sfx: 'slurp', particle: 'hearts', color: '#34D399', floatText: '🍵 清心',
          quips: ['轻啜一盏明前龙井，竹影摇曳，心静自然无 Bug~', '茶香袅袅，且慢品一壶好茶再重构！']
        },
        {
          id: 'bamboo_brush', label: '挥毫落墨', icon: '🖌️', x: 646, y: 426, r: 34, armSide: 'right',
          anim: 'pat', sfx: 'pop', particle: 'stars', color: '#FBBF24', floatText: '🖌️ 稳了!',
          quips: ['提笔蘸墨，挥毫写下两个大字：「一次通过」！', '妙笔生花！这波代码写得如行云流水一般~']
        },
        {
          id: 'bamboo_incense', label: '青瓷香炉', icon: '🪔', x: 748, y: 424, r: 32, armSide: 'right',
          anim: 'wave', sfx: 'chime', particle: 'stars', color: '#A7F3D0', floatText: '☁️ 静气',
          quips: ['檀香青烟袅袅升起，浮躁退散，专注力 +100！', '听风观竹点幽香，写码亦是修行~']
        }
      ]
    },

    'pixel-arcade': {
      id: 'pixel-arcade',
      name: '像素街机厅',
      short: '街机厅',
      icon: '🕹️',
      tag: '摇杆扭蛋',
      aura: '#a855f7',
      bg: 'linear-gradient(155deg, #fcf7ff 0%, #f3e8ff 100%)',
      desk: { top1: '#312E81', top2: '#1E1B4B', front: '#11102E', grain: 'rgba(232,121,249,0.22)', neonEdge: '#A855F7' },
      props: [
        {
          id: 'arcade_stick', label: '搓必杀技', icon: '🕹️', x: 294, y: 422, r: 36, armSide: 'left',
          anim: 'pat', sfx: 'kick', particle: 'sparks', color: '#FACC15', floatText: '💥 COMBO!',
          quips: ['↑↑↓↓←→←→BA！搓出神级连招，把 Bug 一套带走！', 'K.O.!! 完美无伤通关本次单元测试！']
        },
        {
          id: 'arcade_gacha', label: '拧扭蛋机', icon: '🎱', x: 750, y: 404, r: 38, armSide: 'right',
          anim: 'spin', sfx: 'chime', particle: 'confetti', color: '#F472B6', floatText: '✨ SSR!',
          quips: ['咔哒咕噜~ 出金啦！！抽中 SSR 级「零报错护身符」✨', '叮咚~ 扭蛋滚出隐藏款可爱小徽章！']
        },
        {
          id: 'arcade_cola', label: '像素可乐', icon: '🥤', x: 646, y: 426, r: 28, armSide: 'right',
          anim: 'sip', sfx: 'slurp', particle: 'stars', color: '#38BDF8', floatText: '1UP!',
          quips: ['咕咚咕咚~ 喝口像素冰可乐，生命值 1UP！', '电量回满，继续冲击今日 High Score！']
        }
      ]
    },

    'sunlit-garden': {
      id: 'sunlit-garden',
      name: '阳光温室',
      short: '温室',
      icon: '🌿',
      tag: '浇花逗蝶',
      aura: '#84cc16',
      bg: 'linear-gradient(155deg, #f9fef4 0%, #ecfccb 100%)',
      desk: { top1: '#F7F3E9', top2: '#E8E0CE', front: '#C9BEA5', grain: 'rgba(132,204,22,0.18)' },
      props: [
        {
          id: 'garden_water', label: '提壶浇花', icon: '🚿', x: 294, y: 420, r: 36, armSide: 'left',
          anim: 'wave', sfx: 'chime', particle: 'stars', color: '#38BDF8', floatText: '🌸 开花啦',
          quips: ['哗啦啦~ 给桌上的小花浇点露水，瞬间开出金色向日葵！', '多肉喝饱水肉嘟嘟的，看着心情都明朗起来~']
        },
        {
          id: 'garden_pot', label: '捏捏多肉', icon: '🪴', x: 650, y: 422, r: 32, armSide: 'right',
          anim: 'pat', sfx: 'pop', particle: 'hearts', color: '#84CC16', floatText: '🌱 +生机',
          quips: ['轻轻摸一摸胖乎乎的小多肉，绿意值 +50！', '温室里阳光暖洋洋的，植物和代码都在茁壮成长~']
        },
        {
          id: 'garden_butterfly', label: '招手逗蝶', icon: '🦋', x: 766, y: 348, r: 38, armSide: 'right',
          anim: 'wave', sfx: 'pet', particle: 'hearts', color: '#FACC15', floatText: '🦋 翩翩~',
          quips: ['小蝴蝶停在指尖转了一圈！今天一定会有好消息~', '花瓣与蝴蝶一起起舞，太治愈啦 ✨']
        }
      ]
    },

    // =========================================================================
    // 4 BRAND-NEW HIGH-APPEAL SCENES WITH FULL DYNAMIC BACKDROPS + BACKBONES!
    // =========================================================================

    'magic-study': {
      id: 'magic-study',
      name: '魔法书斋',
      short: '魔法屋',
      icon: '🪄',
      tag: '魔药水晶',
      aura: '#8b5cf6',
      bg: 'linear-gradient(155deg, #faf5ff 0%, #e9d5ff 100%)',
      desk: { top1: '#6D4C41', top2: '#4E342E', front: '#35221E', grain: 'rgba(192,132,252,0.22)', neonEdge: '#C084FC' },
      props: [
        {
          id: 'magic_cauldron', label: '搅魔药锅', icon: '🧪', x: 294, y: 422, r: 38, armSide: 'left',
          anim: 'spin', sfx: 'thinking', particle: 'stars', color: '#C084FC', floatText: '✨ 炼成!',
          quips: ['咕嘟咕嘟~ 顺时针搅拌三圈，炼成一锅「零 Bug 幸运药水」！', '紫金色魔药冒泡啦！今晚需求一次全通 ✨']
        },
        {
          id: 'magic_crystal', label: '水晶占卜', icon: '🔮', x: 650, y: 422, r: 34, armSide: 'right',
          anim: 'pat', sfx: 'chime', particle: 'stars', color: '#38BDF8', floatText: '🔮 大吉!',
          quips: ['水晶球泛起星光预言：你下一行代码将惊艳全组！', '占卜结果：今日宜重构、宜发版、忌加班 🔮']
        },
        {
          id: 'magic_quill', label: '悬浮羽笔', icon: '🪶', x: 752, y: 416, r: 32, armSide: 'right',
          anim: 'wave', sfx: 'pop', particle: 'stars', color: '#FDE047', floatText: '✨ 符文+',
          quips: ['沙沙沙~ 魔法羽毛笔自动飞起来帮你把文档都写好啦！', '金色符文落纸生辉，施法速度 +200%！']
        }
      ]
    },

    'starry-camp': {
      id: 'starry-camp',
      name: '星空露营',
      short: '露营',
      icon: '🏕️',
      tag: '篝火吉他',
      aura: '#f97316',
      bg: 'linear-gradient(155deg, #fff7ed 0%, #fed7aa 100%)',
      desk: { top1: '#A9784E', top2: '#8B5E38', front: '#5C3C22', grain: 'rgba(42,24,10,0.24)' },
      props: [
        {
          id: 'camp_marshmallow', label: '烤棉花糖', icon: '🍡', x: 296, y: 420, r: 38, armSide: 'left',
          anim: 'sip', sfx: 'slurp', particle: 'sparks', color: '#FB923C', floatText: '🔥 焦糖香!',
          quips: ['烤得外焦里嫩的棉花糖出炉啦~ 咬一口甜到心坎里！', '噼啪~ 篝火暖烘烘的，再来一串热乎乎棉花糖 🍡']
        },
        {
          id: 'camp_lantern', label: '调露营灯', icon: '🏮', x: 646, y: 422, r: 32, armSide: 'right',
          anim: 'pat', sfx: 'pop', particle: 'stars', color: '#FDE047', floatText: '✨ 暖灯亮',
          quips: ['咔哒~ 复古马灯调到最温柔的琥珀暖光，照亮整片营地~', '萤火虫都被这盏暖黄小露营灯吸引过来啦！']
        },
        {
          id: 'camp_guitar', label: '拨木吉他', icon: '🎸', x: 760, y: 416, r: 38, armSide: 'right',
          anim: 'wave', sfx: 'chime', particle: 'hearts', color: '#FDBA74', floatText: '🎵 叮咚~',
          quips: ['锵——在银河星空下随手扫一段温暖民谣和弦 🎸', '晚风、虫鸣、吉他声，这才是顶级松弛感！']
        }
      ]
    },

    'snow-onsen': {
      id: 'snow-onsen',
      name: '雪夜温泉',
      short: '雪夜',
      icon: '❄️',
      tag: '抹茶暖炉',
      aura: '#38bdf8',
      bg: 'linear-gradient(155deg, #f0f9ff 0%, #bae6fd 100%)',
      desk: { top1: '#F1DEC2', top2: '#DEC39C', front: '#B8976B', grain: 'rgba(130,94,52,0.16)' },
      props: [
        {
          id: 'onsen_matcha', label: '捧热抹茶', icon: '🍵', x: 294, y: 426, r: 34, armSide: 'left',
          anim: 'sip', sfx: 'slurp', particle: 'hearts', color: '#86EFAC', floatText: '♨️ 暖呼呼',
          quips: ['呼——雪夜里双手捧一碗热气腾腾的宇治抹茶，浑身都暖透了！', '窗外落雪纷纷，屋里茶香氤氲，好惬意呀~']
        },
        {
          id: 'onsen_mikan', label: '剥小橘子', icon: '🍊', x: 648, y: 428, r: 30, armSide: 'right',
          anim: 'pat', sfx: 'pop', particle: 'stars', color: '#FB923C', floatText: '🍊 维C+',
          quips: ['剥开一颗清甜爆汁的冬日蜜橘！满屋子都是橘子香气~', '冬天 + 暖桌 + 小橘子 = 宇宙最强治愈组合 🍊']
        },
        {
          id: 'onsen_brazier', label: '拨暖炭炉', icon: '🔥', x: 754, y: 424, r: 34, armSide: 'right',
          anim: 'pat', sfx: 'pet', particle: 'sparks', color: '#F97316', floatText: '🔥 +26°C',
          quips: ['轻轻拨一下红泥小火炉，暖烘烘的炭火噼啪作响~', '室温舒适度拉满，冻手绝不存在！']
        }
      ]
    },

    'cat-cafe': {
      id: 'cat-cafe',
      name: '暖阳猫咖',
      short: '猫咖',
      icon: '🐾',
      tag: '逗猫毛球',
      aura: '#fb7185',
      bg: 'linear-gradient(155deg, #fff1f2 0%, #fecdd3 100%)',
      desk: { top1: '#F6E4CE', top2: '#E7CCB0', front: '#C6A27E', grain: 'rgba(140,96,60,0.16)' },
      props: [
        {
          id: 'catcafe_wand', label: '挥逗猫棒', icon: '🪶', x: 296, y: 416, r: 36, armSide: 'left',
          anim: 'wave', sfx: 'chime', particle: 'hearts', color: '#FB7185', floatText: '🐾 喵呜~',
          quips: ['叮铃铃~ 挥舞羽毛逗猫棒，整间猫咖的小脑袋都跟着转过来啦！', '咻咻~ 躲猫猫时间到，压力全被毛绒绒融化啦 🐾']
        },
        {
          id: 'catcafe_yarn', label: '滚毛线球', icon: '🧶', x: 648, y: 426, r: 32, armSide: 'right',
          anim: 'spin', sfx: 'pop', particle: 'hearts', color: '#F472B6', floatText: '🧶 骨碌~',
          quips: ['骨碌碌~ 粉嫩毛线球滚了一圈又弹回来，超解压！', '顺毛滚线球，再乱的业务逻辑都能理成一条直线~']
        },
        {
          id: 'catcafe_treats', label: '摇小鱼干', icon: '🐟', x: 752, y: 424, r: 32, armSide: 'right',
          anim: 'pat', sfx: 'pet', particle: 'stars', color: '#FACC15', floatText: '🐟 投喂!',
          quips: ['哗啦哗啦~ 摇响香酥小鱼干罐，全员好评度瞬间 MAX！', '奖励乖乖干活的伙伴一条金牌小鱼干 🐟']
        }
      ]
    }
  };

  const BUILTIN_SCENE_ORDER = [
    'ai-lab',
    'cozy-dorm',
    'cyber-tokyo',
    'zen-cafe',
    'space-station',
    'bamboo-study',
    'pixel-arcade',
    'sunlit-garden',
    'magic-study',
    'starry-camp',
    'snow-onsen',
    'cat-cafe'
  ];

  // ===========================================================================
  // 4 Brand-New 60fps Dynamic Backdrops
  // ===========================================================================

  function drawMagicStudyBackdrop(ctx, scene) {
    const t = scene.time;
    // Deep warm magical library stone/wood wall (stable across states; modulated by host-time lighting)
    const wall = ctx.createLinearGradient(0, 0, 0, 440);
    wall.addColorStop(0, '#251B3A');
    wall.addColorStop(1, '#181129');
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, W, 445);

    // Tall gothic pointed-arch starry window on left-center
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(76, 365);
    ctx.lineTo(76, 150);
    ctx.quadraticCurveTo(76, 48, 174, 34);
    ctx.quadraticCurveTo(272, 48, 272, 150);
    ctx.lineTo(272, 365);
    ctx.closePath();
    const sky = ctx.createLinearGradient(0, 34, 0, 365);
    sky.addColorStop(0, '#0F172A');
    sky.addColorStop(0.55, '#312E81');
    sky.addColorStop(1, '#581C87');
    ctx.fillStyle = sky;
    ctx.fill();
    ctx.save();
    ctx.clip();
    // Twinkling constellations + glowing crescent moon
    for (let i = 0; i < 24; i++) {
      const sx = 88 + ((i * 37) % 172);
      const sy = 56 + ((i * 53) % 270);
      const tw = 0.4 + 0.6 * Math.sin(t * 2.6 + i * 1.4);
      ctx.fillStyle = `rgba(254, 240, 138, ${tw.toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(sx, sy, (i % 3 === 0 ? 2.6 : 1.5), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = '#FEF08A';
    ctx.beginPath();
    ctx.arc(210, 118, 26, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#241F5E';
    ctx.beginPath();
    ctx.arc(222, 112, 22, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    // Stone arch frame & leaded mullions
    ctx.strokeStyle = '#4C3966';
    ctx.lineWidth = 8;
    ctx.stroke();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(174, 38);
    ctx.lineTo(174, 365);
    ctx.moveTo(78, 210);
    ctx.lineTo(270, 210);
    ctx.stroke();
    ctx.restore();

    // Enchanted potion & spellbook shelves on right wall
    ctx.save();
    ctx.fillStyle = '#3A2347';
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.6;
    roundRect(ctx, 646, 74, 276, 312, 16);
    ctx.fill();
    ctx.stroke();
    const bookCols = ['#A855F7', '#F59E0B', '#EC4899', '#38BDF8', '#10B981', '#F43F5E'];
    for (let row = 0; row < 3; row++) {
      const sy = 152 + row * 94;
      ctx.fillStyle = '#533266';
      ctx.fillRect(656, sy, 256, 12);
      ctx.strokeRect(656, sy, 256, 12);
      for (let b = 0; b < 7; b++) {
        const bx = 668 + b * 24;
        const bh = 42 + ((b * 11 + row * 7) % 24);
        ctx.fillStyle = bookCols[(b + row * 2) % bookCols.length];
        roundRect(ctx, bx, sy - bh, 19, bh, 4);
        ctx.fill();
        ctx.stroke();
      }
      // Glowing potion flask on right side of each shelf
      const fx = 862;
      const fy = sy - 26;
      const glow = 0.55 + 0.45 * Math.sin(t * 3.2 + row * 2);
      ctx.fillStyle = row === 0 ? `rgba(192,132,252,${glow})` : row === 1 ? `rgba(56,189,248,${glow})` : `rgba(250,204,21,${glow})`;
      ctx.beginPath();
      ctx.arc(fx, fy + 6, 18, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();

    // Floating Hogwarts-style glowing candles drifting softly across upper room!
    for (let i = 0; i < 6; i++) {
      const cx = 315 + i * 62;
      const cy = 78 + (i % 2) * 34 + Math.sin(t * 1.9 + i * 1.3) * 9;
      ctx.save();
      const halo = ctx.createRadialGradient(cx, cy - 16, 2, cx, cy - 16, 28);
      halo.addColorStop(0, 'rgba(254, 240, 138, 0.58)');
      halo.addColorStop(1, 'rgba(254, 240, 138, 0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy - 16, 28, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#FEF9C3';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.4;
      roundRect(ctx, cx - 5, cy - 8, 10, 28, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FACC15';
      ctx.beginPath();
      ctx.ellipse(cx, cy - 15 + Math.sin(t * 12 + i) * 1.5, 4.5, 7.5, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    if (scene.modules.stickyNote) scene._drawCustomStickyPinIfNeeded(ctx, 324, 168);
  }

  function drawStarryCampBackdrop(ctx, scene) {
    const t = scene.time;
    // Deep twilight-to-midnight Milky Way sky
    const sky = ctx.createLinearGradient(0, 0, 0, 420);
    sky.addColorStop(0, '#0B132B');
    sky.addColorStop(0.55, '#1C2541');
    sky.addColorStop(1, '#3A506B');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, 440);

    // Milky Way diagonal soft nebula band
    ctx.save();
    ctx.translate(W * 0.48, 130);
    ctx.rotate(-0.24);
    const mw = ctx.createLinearGradient(-420, 0, 420, 0);
    mw.addColorStop(0, 'rgba(167, 139, 250, 0)');
    mw.addColorStop(0.35, 'rgba(167, 139, 250, 0.14)');
    mw.addColorStop(0.65, 'rgba(125, 211, 252, 0.15)');
    mw.addColorStop(1, 'rgba(125, 211, 252, 0)');
    ctx.fillStyle = mw;
    ctx.fillRect(-440, -52, 880, 104);
    ctx.restore();

    // Twinkling stars + occasional shooting star
    for (let i = 0; i < 42; i++) {
      const sx = (i * 97 + 23) % W;
      const sy = 16 + ((i * 43) % 210);
      const a = 0.35 + 0.65 * Math.abs(Math.sin(t * 1.8 + i * 0.9));
      ctx.fillStyle = `rgba(255, 250, 224, ${a.toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(sx, sy, (i % 5 === 0 ? 2.5 : 1.4), 0, Math.PI * 2);
      ctx.fill();
    }
    const meteorU = (t * 0.22) % 1;
    if (meteorU < 0.18) {
      const p = meteorU / 0.18;
      const mx = 140 + p * 260;
      const my = 44 + p * 92;
      ctx.strokeStyle = `rgba(254, 240, 138, ${(1 - p) * 0.85})`;
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.moveTo(mx, my);
      ctx.lineTo(mx - 42, my - 15);
      ctx.stroke();
    }

    // Distant pine mountain silhouettes
    ctx.fillStyle = '#152238';
    ctx.beginPath();
    ctx.moveTo(0, 360);
    ctx.lineTo(130, 250);
    ctx.lineTo(290, 330);
    ctx.lineTo(480, 225);
    ctx.lineTo(690, 320);
    ctx.lineTo(840, 242);
    ctx.lineTo(W, 330);
    ctx.lineTo(W, 440);
    ctx.lineTo(0, 440);
    ctx.closePath();
    ctx.fill();

    // Cozy glowing amber A-frame camping tent on left
    ctx.save();
    ctx.fillStyle = '#F59E0B';
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.6;
    ctx.beginPath();
    ctx.moveTo(42, 405);
    ctx.lineTo(176, 198);
    ctx.lineTo(312, 405);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Warm tent doorway glow
    const tentGlow = ctx.createRadialGradient(176, 335, 10, 176, 335, 95);
    tentGlow.addColorStop(0, '#FEF08A');
    tentGlow.addColorStop(1, '#EA580C');
    ctx.fillStyle = tentGlow;
    ctx.beginPath();
    ctx.moveTo(124, 405);
    ctx.lineTo(176, 252);
    ctx.lineTo(228, 405);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.restore();

    // Pine trees on right + warm fairy string lights overhead
    const drawPine = (px, py, sc) => {
      ctx.fillStyle = '#14362B';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      for (let k = 0; k < 3; k++) {
        const y0 = py - k * 34 * sc;
        const hw = (56 - k * 12) * sc;
        ctx.beginPath();
        ctx.moveTo(px - hw, y0);
        ctx.lineTo(px, y0 - 58 * sc);
        ctx.lineTo(px + hw, y0);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      }
    };
    drawPine(796, 396, 1.15);
    drawPine(888, 404, 0.95);

    // Overhead warm fairy string lights
    ctx.strokeStyle = '#475569';
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    ctx.moveTo(0, 62);
    ctx.quadraticCurveTo(W * 0.5, 118, W, 56);
    ctx.stroke();
    for (let i = 1; i <= 9; i++) {
      const u = i / 10;
      const lx = u * W;
      const ly = (1 - u) * (1 - u) * 62 + 2 * (1 - u) * u * 118 + u * u * 56;
      const pulse = 0.72 + 0.28 * Math.sin(t * 3 + i);
      ctx.fillStyle = `rgba(253, 224, 71, ${pulse * 0.35})`;
      ctx.beginPath();
      ctx.arc(lx, ly + 8, 16, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#FEF08A';
      ctx.beginPath();
      ctx.arc(lx, ly + 8, 5.5, 0, Math.PI * 2);
      ctx.fill();
    }

    // Floating warm golden fireflies!
    for (let i = 0; i < 16; i++) {
      const fx = ((i * 89 + Math.sin(t * 0.9 + i) * 48) % W + W) % W;
      const fy = 220 + ((i * 57 + Math.cos(t * 1.1 + i * 1.7) * 26) % 185);
      const a = 0.3 + 0.7 * Math.abs(Math.sin(t * 2.4 + i));
      ctx.fillStyle = `rgba(253, 224, 71, ${a.toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(fx, fy, 3.2, 0, Math.PI * 2);
      ctx.fill();
    }

    if (scene.modules.stickyNote) scene._drawCustomStickyPinIfNeeded(ctx, 326, 132);
  }

  function drawSnowOnsenBackdrop(ctx, scene) {
    const t = scene.time;
    // Warm Japanese ryokan cedar & cream plaster interior wall
    const wall = ctx.createLinearGradient(0, 0, 0, 440);
    wall.addColorStop(0, '#EFE4D2');
    wall.addColorStop(1, '#DECBB0');
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, W, 445);

    // Timber beams (horizontal bottom stroke only so top beam extends seamlessly into wide windows)
    ctx.fillStyle = '#8C5E3C';
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;
    ctx.fillRect(0, 0, W, 32);
    ctx.beginPath();
    ctx.moveTo(0, 32);
    ctx.lineTo(W, 32);
    ctx.stroke();
    ctx.fillRect(28, 32, 24, 410);
    ctx.fillRect(W - 52, 32, 24, 410);

    // Wide panoramic shoji-framed snowy night window (center-left & center-right)
    ctx.save();
    roundRect(ctx, 84, 58, 512, 304, 10);
    const sky = ctx.createLinearGradient(0, 58, 0, 362);
    sky.addColorStop(0, '#0F172A');
    sky.addColorStop(0.52, '#1E3A5F');
    sky.addColorStop(1, '#3B6488');
    ctx.fillStyle = sky;
    ctx.fill();
    ctx.save();
    ctx.clip();

    // Soft full winter moon + snowy cedar slope + warm outdoor onsen steam
    ctx.fillStyle = '#F8FAFC';
    ctx.beginPath();
    ctx.arc(496, 122, 28, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#E2E8F0';
    ctx.beginPath();
    ctx.moveTo(80, 362);
    ctx.quadraticCurveTo(230, 260, 405, 315);
    ctx.quadraticCurveTo(510, 275, 600, 330);
    ctx.lineTo(600, 365);
    ctx.lineTo(80, 365);
    ctx.closePath();
    ctx.fill();

    // Red autumn/winter maple branch peeking from top-left
    ctx.strokeStyle = '#5C3A21';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(82, 92);
    ctx.quadraticCurveTo(156, 124, 212, 114);
    ctx.stroke();
    for (const [lx, ly] of [[126, 108], [154, 118], [184, 106], [206, 118], [142, 94]]) {
      ctx.fillStyle = '#EF4444';
      ctx.beginPath();
      ctx.arc(lx, ly + Math.sin(t * 2 + lx) * 2, 11, 0, Math.PI * 2);
      ctx.fill();
    }

    // Drifting peaceful snowflakes
    ctx.fillStyle = 'rgba(255, 255, 255, 0.88)';
    for (let i = 0; i < 36; i++) {
      const sx = 84 + ((i * 59 + Math.sin(t * 1.1 + i) * 24 + 512) % 512);
      const sy = 58 + ((i * 41 + t * (22 + (i % 4) * 7)) % 304);
      ctx.beginPath();
      ctx.arc(sx, sy, 1.8 + (i % 3) * 1.1, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
    ctx.strokeStyle = '#7C4D2B';
    ctx.lineWidth = 9;
    ctx.stroke();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3;
    ctx.stroke();
    // Wooden shoji lattice dividers
    ctx.strokeStyle = '#7C4D2B';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(254, 58);
    ctx.lineTo(254, 362);
    ctx.moveTo(426, 58);
    ctx.lineTo(426, 362);
    ctx.moveTo(84, 286);
    ctx.lineTo(596, 286);
    ctx.stroke();
    ctx.restore();

    // Hanging Japanese calligraphy scroll + warm paper lantern on right wall
    ctx.save();
    ctx.fillStyle = '#FFFDF7';
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;
    roundRect(ctx, 646, 68, 124, 246, 6);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#B91C1C';
    ctx.fillRect(646, 68, 124, 22);
    ctx.fillRect(646, 294, 124, 20);
    ctx.fillStyle = '#2F2530';
    ctx.font = '900 34px "KaiTi", "STKaiti", "Microsoft YaHei", serif';
    ctx.textAlign = 'center';
    ctx.fillText('雪', 708, 152);
    ctx.fillText('見', 708, 204);
    ctx.fillText('湯', 708, 256);

    // Warm paper lantern glow on far right
    const lx = 846;
    const ly = 152 + Math.sin(t * 1.5) * 4;
    const lg = ctx.createRadialGradient(lx, ly, 8, lx, ly, 76);
    lg.addColorStop(0, 'rgba(254, 240, 138, 0.65)');
    lg.addColorStop(1, 'rgba(254, 240, 138, 0)');
    ctx.fillStyle = lg;
    ctx.beginPath();
    ctx.arc(lx, ly, 76, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#FEF3C7';
    ctx.beginPath();
    ctx.ellipse(lx, ly, 32, 42, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();

    if (scene.modules.stickyNote) scene._drawCustomStickyPinIfNeeded(ctx, 648, 326);
  }

  function drawCatCafeBackdrop(ctx, scene) {
    const t = scene.time;
    // Soft creamy pastel peach wall
    const wall = ctx.createLinearGradient(0, 0, 0, 440);
    wall.addColorStop(0, '#FFF7ED');
    wall.addColorStop(1, '#FFEDD5');
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, W, 445);

    // Warm wainscoting wood paneling along lower wall
    ctx.fillStyle = '#F5D8B8';
    ctx.fillRect(0, 310, W, 135);
    ctx.strokeStyle = '#D9B18A';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(0, 310);
    ctx.lineTo(W, 310);
    ctx.stroke();

    // Big sunlit window with soft diagonal sunbeams on left
    ctx.save();
    roundRect(ctx, 56, 54, 268, 232, 16);
    const sky = ctx.createLinearGradient(0, 54, 0, 286);
    sky.addColorStop(0, '#7DD3FC');
    sky.addColorStop(1, '#FEF9C3');
    ctx.fillStyle = sky;
    ctx.fill();
    ctx.save();
    ctx.clip();
    // Fluffy clouds drifting outside
    ctx.fillStyle = 'rgba(255,255,255,0.92)';
    const cx1 = 110 + ((t * 14) % 240) - 40;
    ctx.beginPath();
    ctx.arc(cx1, 120, 24, 0, Math.PI * 2);
    ctx.arc(cx1 + 22, 114, 28, 0, Math.PI * 2);
    ctx.arc(cx1 + 48, 122, 20, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    ctx.strokeStyle = '#FFFFFF';
    ctx.lineWidth = 9;
    ctx.stroke();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(190, 54);
    ctx.lineTo(190, 286);
    ctx.moveTo(56, 170);
    ctx.lineTo(324, 170);
    ctx.stroke();
    ctx.restore();

    // Cute pastel cat-paw wall sign in top-center
    ctx.save();
    ctx.translate(476, 92);
    ctx.fillStyle = '#FFE4E6';
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;
    roundRect(ctx, -96, -32, 192, 62, 18);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#BE123C';
    ctx.font = '900 20px "Microsoft YaHei", sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('🐾 NYAN CAFE', 0, 7);
    ctx.restore();

    // Multi-level wooden cat tree & sleeping mini kitty silhouette on right!
    ctx.save();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.4;
    // Sisal scratching posts
    ctx.fillStyle = '#D6B08A';
    ctx.fillRect(732, 162, 24, 250);
    ctx.strokeRect(732, 162, 24, 250);
    ctx.fillRect(838, 224, 24, 190);
    ctx.strokeRect(838, 224, 24, 190);
    // Soft plush platforms
    ctx.fillStyle = '#FFF1F2';
    roundRect(ctx, 678, 146, 146, 22, 10);
    ctx.fill();
    ctx.stroke();
    roundRect(ctx, 766, 214, 142, 22, 10);
    ctx.fill();
    ctx.stroke();
    // Cozy cat condo box
    ctx.fillStyle = '#FDBA74';
    roundRect(ctx, 686, 284, 118, 96, 16);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#7C2D12';
    ctx.beginPath();
    ctx.arc(745, 336, 30, 0, Math.PI * 2);
    ctx.fill();
    // Tiny napping cream kitten curled on top perch with gently swaying tail!
    const breathe = Math.sin(t * 2.2) * 2.5;
    ctx.fillStyle = '#FED7AA';
    ctx.beginPath();
    ctx.ellipse(748, 134 + breathe * 0.4, 34, 20 + breathe * 0.3, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    // Kitten ears
    ctx.beginPath();
    ctx.moveTo(722, 122);
    ctx.lineTo(718, 104);
    ctx.lineTo(734, 116);
    ctx.moveTo(744, 118);
    ctx.lineTo(752, 102);
    ctx.lineTo(758, 118);
    ctx.fill();
    ctx.stroke();
    // Swaying dangling tail over edge of perch
    ctx.strokeStyle = '#FB923C';
    ctx.lineWidth = 9;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(780, 140);
    ctx.quadraticCurveTo(796 + Math.sin(t * 2.4) * 12, 174, 782 + Math.sin(t * 2.4) * 18, 194);
    ctx.stroke();
    ctx.restore();

    if (scene.modules.stickyNote) scene._drawCustomStickyPinIfNeeded(ctx, 356, 148);
  }

  // ===========================================================================
  // Bespoke Interactive Foreground Props Renderer (Draws Each Scene's Props!)
  // ===========================================================================

  function drawSceneProp(ctx, scene, prop, bounce, time) {
    const x = prop.x;
    const y = prop.y;
    const sq = Math.sin(bounce * Math.PI * 2.2) * bounce * 0.16;
    const hop = Math.abs(Math.sin(bounce * Math.PI)) * bounce * 14;

    ctx.save();
    ctx.translate(x, y - hop);
    ctx.scale(1 + sq, 1 - sq);
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.2;

    switch (prop.id) {
      case 'dorm_lamp': {
        // Cute glowing cat-ear nightlight
        const glow = 0.5 + 0.35 * Math.sin(time * 2.4) + bounce * 0.3;
        const g = ctx.createRadialGradient(0, -10, 6, 0, -10, 52);
        g.addColorStop(0, `rgba(254, 240, 138, ${Math.min(0.85, glow)})`);
        g.addColorStop(1, 'rgba(254, 240, 138, 0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(0, -10, 52, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#FEF9C3';
        ctx.beginPath();
        ctx.moveTo(-18, -20); ctx.lineTo(-22, -38); ctx.lineTo(-6, -26);
        ctx.moveTo(18, -20); ctx.lineTo(22, -38); ctx.lineTo(6, -26);
        ctx.fill(); ctx.stroke();
        ctx.beginPath();
        ctx.ellipse(0, -6, 24, 21, 0, 0, Math.PI * 2);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FB7185';
        ctx.beginPath(); ctx.arc(-9, -4, 3, 0, Math.PI * 2); ctx.arc(9, -4, 3, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F59E0B';
        roundRect(ctx, -18, 12, 36, 9, 4); ctx.fill(); ctx.stroke();
        break;
      }
      case 'dorm_vinyl': {
        // Mini retro vinyl turntable spinning!
        ctx.fillStyle = '#B45309';
        roundRect(ctx, -34, -8, 68, 28, 7); ctx.fill(); ctx.stroke();
        ctx.save();
        ctx.translate(-4, 5);
        ctx.rotate(time * (2.6 + bounce * 8));
        ctx.fillStyle = '#1E293B';
        ctx.beginPath(); ctx.ellipse(0, 0, 22, 11, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#F43F5E';
        ctx.beginPath(); ctx.ellipse(0, 0, 7, 3.5, 0, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
        ctx.strokeStyle = '#E2E8F0';
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(24, -4); ctx.lineTo(14, 8); ctx.stroke();
        break;
      }
      case 'dorm_cocoa': {
        ctx.fillStyle = '#FB7185';
        roundRect(ctx, -18, -14, 36, 32, 8); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(18, 2, 8, -Math.PI * 0.5, Math.PI * 0.5); ctx.stroke();
        ctx.fillStyle = '#FFFBEB';
        ctx.beginPath(); ctx.arc(-6, -14, 5, 0, Math.PI * 2); ctx.arc(5, -14, 5, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'cyber_orb': {
        // Floating holographic cyber sphere
        const r = 22 + Math.sin(time * 4) * 1.5;
        const g = ctx.createRadialGradient(0, -10, 4, 0, -10, 36);
        g.addColorStop(0, 'rgba(34, 211, 238, 0.85)');
        g.addColorStop(1, 'rgba(34, 211, 238, 0)');
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(0, -10, 36, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#0891B2';
        ctx.beginPath(); ctx.arc(0, -10, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '#67E8F9';
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.ellipse(0, -10, r + 6, 7, time * 1.4, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '#334155';
        roundRect(ctx, -16, 14, 32, 8, 4); ctx.fill(); ctx.stroke();
        break;
      }
      case 'cyber_soda': {
        ctx.fillStyle = '#EC4899';
        roundRect(ctx, -14, -22, 28, 42, 6); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#22D3EE';
        ctx.fillRect(-12, -8, 24, 14);
        ctx.fillStyle = '#CBD5E1';
        roundRect(ctx, -12, -26, 24, 6, 3); ctx.fill(); ctx.stroke();
        break;
      }
      case 'cyber_drone': {
        const hover = Math.sin(time * 4.5) * 6;
        ctx.translate(0, hover);
        ctx.fillStyle = '#1E293B';
        roundRect(ctx, -24, -10, 48, 18, 9); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#38BDF8';
        ctx.beginPath(); ctx.arc(0, -1, 6, 0, Math.PI * 2); ctx.fill();
        // Spinning mini rotors
        ctx.strokeStyle = '#67E8F9';
        ctx.lineWidth = 3;
        const rw = 10 + Math.abs(Math.sin(time * 36)) * 10;
        ctx.beginPath();
        ctx.moveTo(-22 - rw, -14); ctx.lineTo(-22 + rw, -14);
        ctx.moveTo(22 - rw, -14); ctx.lineTo(22 + rw, -14);
        ctx.stroke();
        break;
      }
      case 'cafe_maneki': {
        // Adorable waving Lucky Cat (Maneki-Neko)
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.ellipse(0, 2, 20, 22, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(0, -16, 17, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#EF4444';
        roundRect(ctx, -14, -2, 28, 7, 3); ctx.fill();
        ctx.fillStyle = '#FACC15';
        ctx.beginPath(); ctx.arc(0, 6, 6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        // Beckoning raised paw!
        const pawY = -14 + Math.sin(time * (4 + bounce * 10)) * 5;
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.ellipse(-18, pawY, 7, 11, -0.25, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      }
      case 'cafe_cake': {
        // Strawberry shortcake slice on white plate
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.ellipse(0, 14, 28, 9, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FEF3C7';
        ctx.beginPath(); ctx.moveTo(-20, 12); ctx.lineTo(20, 12); ctx.lineTo(16, -12); ctx.lineTo(-18, -8); ctx.closePath();
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FB7185';
        ctx.fillRect(-18, 0, 36, 5);
        ctx.fillStyle = '#EF4444';
        ctx.beginPath(); ctx.arc(0, -16, 8, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      }
      case 'cafe_chime': {
        const sway = Math.sin(time * 2.4 + bounce * 10) * (0.14 + bounce * 0.35);
        ctx.rotate(sway);
        ctx.fillStyle = 'rgba(186, 230, 253, 0.85)';
        ctx.beginPath(); ctx.arc(0, 0, 22, Math.PI, 0, false); ctx.lineTo(22, 10); ctx.lineTo(-22, 10); ctx.closePath();
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FB7185';
        roundRect(ctx, -7, 16, 14, 34, 4); ctx.fill(); ctx.stroke();
        break;
      }
      case 'space_globe': {
        // Rotating holographic Earth globe
        ctx.fillStyle = '#0284C7';
        ctx.beginPath(); ctx.arc(0, -12, 23, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#34D399';
        const rot = Math.sin(time * (1.6 + bounce * 6)) * 10;
        ctx.beginPath(); ctx.ellipse(rot - 4, -15, 10, 7, 0.3, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.ellipse(rot + 7, -5, 7, 5, -0.2, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '#7DD3FC';
        ctx.lineWidth = 2.4;
        ctx.beginPath(); ctx.ellipse(0, -12, 31, 8, -0.25, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '#475569';
        roundRect(ctx, -16, 14, 32, 8, 4); ctx.fill(); ctx.stroke();
        break;
      }
      case 'space_drop': {
        // Floating zero-G tea water orb!
        const bob = Math.sin(time * 3.1) * 7;
        ctx.translate(0, bob);
        const wg = ctx.createRadialGradient(-6, -6, 3, 0, 0, 22);
        wg.addColorStop(0, 'rgba(224, 242, 254, 0.96)');
        wg.addColorStop(0.55, 'rgba(56, 189, 248, 0.78)');
        wg.addColorStop(1, 'rgba(2, 132, 199, 0.62)');
        ctx.fillStyle = wg;
        ctx.beginPath(); ctx.arc(0, 0, 20, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.85)';
        ctx.beginPath(); ctx.ellipse(-7, -7, 5, 3, -0.5, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'space_core': {
        ctx.fillStyle = '#1E293B';
        roundRect(ctx, -22, -24, 44, 44, 10); ctx.fill(); ctx.stroke();
        const pulse = 10 + Math.sin(time * 5) * 2.5 + bounce * 4;
        ctx.fillStyle = '#38BDF8';
        ctx.beginPath(); ctx.arc(0, -2, pulse, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#E0F2FE';
        ctx.beginPath(); ctx.arc(0, -2, pulse * 0.45, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'bamboo_tea': {
        // Zisha clay teapot + steaming teacup
        ctx.fillStyle = '#9A3412';
        ctx.beginPath(); ctx.ellipse(-6, 4, 21, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(-6, -12, 6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#D1FAE5';
        roundRect(ctx, 14, 4, 18, 15, 5); ctx.fill(); ctx.stroke();
        // Rising tea aroma wisps
        ctx.strokeStyle = 'rgba(255,255,255,0.68)';
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(23, 0); ctx.quadraticCurveTo(23 + Math.sin(time * 3) * 6, -16, 25, -28);
        ctx.stroke();
        break;
      }
      case 'bamboo_brush': {
        // Inkstone + calligraphy brush
        ctx.fillStyle = '#334155';
        roundRect(ctx, -26, 2, 48, 18, 6); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#0F172A';
        ctx.beginPath(); ctx.ellipse(-4, 10, 14, 5, 0, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '#92400E';
        ctx.lineWidth = 6;
        ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(-18, -16); ctx.lineTo(24, 4); ctx.stroke();
        break;
      }
      case 'bamboo_incense': {
        ctx.fillStyle = '#6EE7B7';
        ctx.beginPath(); ctx.ellipse(0, 6, 20, 14, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = 'rgba(236, 253, 245, 0.78)';
        ctx.lineWidth = 2.8;
        ctx.beginPath();
        ctx.moveTo(0, -8);
        ctx.bezierCurveTo(-12 + Math.sin(time * 2.5) * 6, -24, 12 + Math.cos(time * 2.2) * 6, -38, 0, -54);
        ctx.stroke();
        break;
      }
      case 'arcade_stick': {
        // Retro arcade fight-stick + colorful buttons
        ctx.fillStyle = '#1E293B';
        roundRect(ctx, -34, 0, 68, 22, 7); ctx.fill(); ctx.stroke();
        const tilt = Math.sin(time * 3 + bounce * 18) * (0.12 + bounce * 0.45);
        ctx.save();
        ctx.translate(-14, 2);
        ctx.rotate(tilt);
        ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 5;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -24); ctx.stroke();
        ctx.fillStyle = '#EF4444'; ctx.strokeStyle = INK; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(0, -26, 11, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.restore();
        for (const [bx, by, col] of [[8, 6, '#38BDF8'], [22, 6, '#FACC15'], [15, 14, '#F472B6']]) {
          ctx.fillStyle = col;
          ctx.beginPath(); ctx.arc(bx, by, 5.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
        break;
      }
      case 'arcade_gacha': {
        // Mini tabletop gachapon capsule machine!
        ctx.fillStyle = '#EC4899';
        roundRect(ctx, -24, 4, 48, 30, 8); ctx.fill(); ctx.stroke();
        ctx.fillStyle = 'rgba(224, 242, 254, 0.82)';
        ctx.beginPath(); ctx.arc(0, -14, 24, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        for (const [cx, cy, col] of [[-9, -10, '#FACC15'], [8, -12, '#38BDF8'], [0, -22, '#F472B6'], [1, -4, '#4ADE80']]) {
          ctx.fillStyle = col;
          ctx.beginPath(); ctx.arc(cx, cy, 7.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
        ctx.fillStyle = '#F8FAFC';
        ctx.beginPath(); ctx.arc(0, 18, 7, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      }
      case 'arcade_cola': {
        ctx.fillStyle = '#2563EB';
        roundRect(ctx, -13, -18, 26, 38, 6); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FACC15';
        ctx.fillRect(-11, -5, 22, 10);
        break;
      }
      case 'garden_water': {
        // Mint watering can
        ctx.fillStyle = '#6EE7B7';
        roundRect(ctx, -18, -14, 34, 32, 8); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(16, 4); ctx.lineTo(34, -14); ctx.lineTo(38, -8); ctx.lineTo(16, 12); ctx.closePath();
        ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(-18, 2, 11, Math.PI * 0.5, Math.PI * 1.5); ctx.stroke();
        break;
      }
      case 'garden_pot': {
        // Terracotta pot with blooming sunflower/succulent
        ctx.fillStyle = '#EA580C';
        ctx.beginPath(); ctx.moveTo(-18, -2); ctx.lineTo(18, -2); ctx.lineTo(14, 22); ctx.lineTo(-14, 22); ctx.closePath();
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#4ADE80';
        ctx.beginPath(); ctx.ellipse(-10, -8, 10, 7, -0.4, 0, Math.PI * 2); ctx.ellipse(10, -8, 10, 7, 0.4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FACC15';
        ctx.beginPath(); ctx.arc(0, -18, 11 + bounce * 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#78350F';
        ctx.beginPath(); ctx.arc(0, -18, 5, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'garden_butterfly': {
        const fl = Math.abs(Math.sin(time * (7 + bounce * 10)));
        const by = Math.sin(time * 2.8) * 10;
        ctx.translate(0, by);
        ctx.fillStyle = '#FACC15';
        ctx.beginPath(); ctx.ellipse(-10 * fl - 3, -4, 13 * fl + 4, 10, -0.3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.ellipse(10 * fl + 3, -4, 13 * fl + 4, 10, 0.3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = INK;
        ctx.beginPath(); ctx.ellipse(0, 0, 3, 10, 0, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'magic_cauldron': {
        // Bubbling purple-gold potion cauldron!
        ctx.fillStyle = '#1E1B4B';
        ctx.beginPath(); ctx.ellipse(0, 4, 28, 22, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#A855F7';
        ctx.beginPath(); ctx.ellipse(0, -10, 22, 7, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        // Rising glowing potion bubbles
        for (let i = 0; i < 3; i++) {
          const bu = (time * 1.4 + i * 0.33) % 1;
          ctx.fillStyle = i % 2 === 0 ? '#E879F9' : '#FDE047';
          ctx.beginPath();
          ctx.arc(-8 + i * 8, -14 - bu * 28, 4.5 * (1 - bu * 0.4), 0, Math.PI * 2);
          ctx.fill();
        }
        break;
      }
      case 'magic_crystal': {
        const g = ctx.createRadialGradient(-4, -14, 4, 0, -10, 32);
        g.addColorStop(0, '#E0F2FE');
        g.addColorStop(0.5, '#A855F7');
        g.addColorStop(1, '#4C1D95');
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(0, -10, 22, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#F59E0B';
        roundRect(ctx, -18, 10, 36, 10, 4); ctx.fill(); ctx.stroke();
        break;
      }
      case 'magic_quill': {
        // Inkpot + levitating golden feather quill!
        ctx.fillStyle = '#312E81';
        roundRect(ctx, -14, 2, 28, 20, 6); ctx.fill(); ctx.stroke();
        const qw = Math.sin(time * 4.5) * 4;
        ctx.save();
        ctx.translate(4, -6 + qw);
        ctx.rotate(0.32 + Math.sin(time * 6) * 0.12);
        ctx.fillStyle = '#FDE047';
        ctx.beginPath(); ctx.ellipse(0, -20, 9, 24, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.restore();
        break;
      }
      case 'camp_marshmallow': {
        // Tabletop mini campfire brazier + roasting marshmallow skewer!
        ctx.fillStyle = '#475569';
        roundRect(ctx, -26, 6, 52, 16, 6); ctx.fill(); ctx.stroke();
        const fl = 1 + Math.sin(time * 11) * 0.14;
        ctx.fillStyle = '#F97316';
        ctx.beginPath(); ctx.moveTo(-16, 8); ctx.quadraticCurveTo(0, -28 * fl, 16, 8); ctx.closePath(); ctx.fill();
        ctx.fillStyle = '#FDE047';
        ctx.beginPath(); ctx.moveTo(-9, 8); ctx.quadraticCurveTo(0, -16 * fl, 9, 8); ctx.closePath(); ctx.fill();
        // Skewer with golden-toasted marshmallow
        ctx.strokeStyle = '#92400E'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(30, -28); ctx.lineTo(-4, -10); ctx.stroke();
        ctx.fillStyle = '#FFFBEB'; ctx.strokeStyle = INK; ctx.lineWidth = 2.6;
        roundRect(ctx, -10, -20, 16, 14, 5); ctx.fill(); ctx.stroke();
        break;
      }
      case 'camp_lantern': {
        const lg = ctx.createRadialGradient(0, -6, 4, 0, -6, 44);
        lg.addColorStop(0, 'rgba(253, 224, 71, 0.72)');
        lg.addColorStop(1, 'rgba(253, 224, 71, 0)');
        ctx.fillStyle = lg;
        ctx.beginPath(); ctx.arc(0, -6, 44, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#FEF08A';
        roundRect(ctx, -14, -18, 28, 28, 6); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#B91C1C';
        roundRect(ctx, -18, 10, 36, 10, 4); ctx.fill(); ctx.stroke();
        roundRect(ctx, -16, -24, 32, 7, 3); ctx.fill(); ctx.stroke();
        break;
      }
      case 'camp_guitar': {
        ctx.rotate(-0.22);
        ctx.fillStyle = '#D97706';
        ctx.beginPath(); ctx.ellipse(0, 6, 20, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#78350F';
        ctx.beginPath(); ctx.arc(0, 6, 6, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#92400E';
        roundRect(ctx, -4, -34, 8, 28, 3); ctx.fill(); ctx.stroke();
        break;
      }
      case 'onsen_matcha': {
        ctx.fillStyle = '#334155';
        ctx.beginPath(); ctx.ellipse(0, 6, 24, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#4ADE80';
        ctx.beginPath(); ctx.ellipse(0, -2, 19, 7, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = 'rgba(255,255,255,0.75)'; ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.moveTo(-6, -12); ctx.quadraticCurveTo(-2 + Math.sin(time * 3) * 5, -26, -6, -38); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(6, -12); ctx.quadraticCurveTo(10 + Math.cos(time * 3) * 5, -24, 6, -36); ctx.stroke();
        break;
      }
      case 'onsen_mikan': {
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.ellipse(0, 12, 26, 9, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        for (const [mx, my] of [[-10, 4], [10, 4], [0, -7]]) {
          ctx.fillStyle = '#F97316';
          ctx.beginPath(); ctx.ellipse(mx, my, 11, 9, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
        ctx.fillStyle = '#22C55E';
        ctx.beginPath(); ctx.ellipse(4, -16, 6, 3, -0.4, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'onsen_brazier': {
        ctx.fillStyle = '#B45309';
        ctx.beginPath(); ctx.ellipse(0, 6, 24, 16, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        const glow = 0.65 + 0.35 * Math.sin(time * 7);
        ctx.fillStyle = `rgba(249, 115, 22, ${glow})`;
        ctx.beginPath(); ctx.ellipse(0, -2, 16, 6, 0, 0, Math.PI * 2); ctx.fill();
        break;
      }
      case 'catcafe_wand': {
        ctx.strokeStyle = '#92400E'; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(-16, 20); ctx.lineTo(14, -22); ctx.stroke();
        const sw = Math.sin(time * (4 + bounce * 10)) * 10;
        ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(14, -22); ctx.lineTo(14 + sw, 4); ctx.stroke();
        ctx.fillStyle = '#FB7185'; ctx.strokeStyle = INK; ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.ellipse(14 + sw, 10, 10, 6, 0.3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        break;
      }
      case 'catcafe_yarn': {
        ctx.rotate(time * 0.6 + bounce * 8);
        ctx.fillStyle = '#F472B6';
        ctx.beginPath(); ctx.arc(0, 0, 20, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '#FBCFE8'; ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.arc(-4, -2, 14, -0.8, 1.8); ctx.stroke();
        ctx.beginPath(); ctx.arc(6, 4, 13, 2.2, 4.8); ctx.stroke();
        break;
      }
      case 'catcafe_treats': {
        ctx.fillStyle = '#FDE68A';
        roundRect(ctx, -18, -16, 36, 36, 8); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#F59E0B';
        roundRect(ctx, -20, -22, 40, 9, 4); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#0284C7';
        ctx.beginPath(); ctx.ellipse(0, 2, 10, 5, 0, 0, Math.PI * 2); ctx.fill();
        break;
      }
      default:
        break;
    }

    ctx.restore();
  }

  global.SCENE_BACKBONES = SCENE_BACKBONES;
  global.BUILTIN_SCENE_ORDER = BUILTIN_SCENE_ORDER;
  global.drawMagicStudyBackdrop = drawMagicStudyBackdrop;
  global.drawStarryCampBackdrop = drawStarryCampBackdrop;
  global.drawSnowOnsenBackdrop = drawSnowOnsenBackdrop;
  global.drawCatCafeBackdrop = drawCatCafeBackdrop;
  global.drawSceneProp = drawSceneProp;
})(window);
