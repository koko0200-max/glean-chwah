import { defineConfig } from 'vitepress'

export default defineConfig({
  title: '拾遗 GleanChwah',
  description: '通用 AI Agent 框架 — 融合自进化学习、多 Agent 协作、企业级安全',
  lang: 'zh-CN',
  lastUpdated: true,
  cleanUrls: true,

  // Git 仓库信息（自动生成「编辑此页」按钮）
  ...(process.env.GIT_REPO ? {
    editLink: {
      pattern: 'https://gitee.com/koko0200/glean-chwah/edit/master/docs-site/:path',
      text: '在 Gitee 上编辑此页'
    }
  } : {}),

  themeConfig: {
    nav: [
      { text: '指南', link: '/guide/what-is-gleanchwah', activeMatch: '^/guide/' },
      { text: 'API 参考', link: '/api/overview', activeMatch: '^/api/' },
      { text: '插件', link: '/plugins/registry', activeMatch: '^/plugins/' },
      { text: '社区', link: '/community/community', activeMatch: '^/community/' },
      { text: '博客', link: '/blog/', activeMatch: '^/blog/' },
      { text: 'GitHub', link: 'https://gitee.com/koko0200/glean-chwah' },
    ],

    sidebar: {
      '/guide/': [
        {
          text: '入门',
          items: [
            { text: '什么是拾遗？', link: '/guide/what-is-gleanchwah' },
            { text: '快速开始', link: '/guide/getting-started' },
            { text: '架构概览', link: '/guide/architecture' },
            { text: '核心概念', link: '/guide/core-concepts' },
          ],
        },
        {
          text: '功能模块',
          items: [
            { text: 'Agent 系统', link: '/guide/agents' },
            { text: '技能系统', link: '/guide/skills' },
            { text: '学习循环', link: '/guide/learning-loop' },
            { text: '知识库 RAG', link: '/guide/rag' },
            { text: '分析引擎', link: '/guide/analytics' },
            { text: '插件开发', link: '/guide/plugin-development' },
          ],
        },
        {
          text: '部署与运维',
          items: [
            { text: 'Docker 部署', link: '/guide/docker' },
            { text: '桌面端', link: '/guide/desktop' },
            { text: '性能调优', link: '/guide/performance' },
            { text: '安全最佳实践', link: '/guide/security' },
          ],
        },
      ],

      '/api/': [
        {
          text: 'API 总览',
          items: [
            { text: 'REST API 端点', link: '/api/overview' },
            { text: 'Python SDK', link: '/api/python-sdk' },
          ],
        },
        {
          text: '核心模块',
          items: [
            { text: 'UnifiedAgent', link: '/api/unified-agent' },
            { text: 'AgentManager', link: '/api/agent-manager' },
            { text: 'SkillSystem', link: '/api/skill-system' },
            { text: 'Orchestrator', link: '/api/orchestrator' },
            { text: 'Memory & Learning', link: '/api/memory' },
          ],
        },
        {
          text: '分析引擎',
          items: [
            { text: 'OLAP 多维分析', link: '/api/olap' },
            { text: 'SQL 生成', link: '/api/sql-generation' },
            { text: '异常检测', link: '/api/anomaly' },
            { text: '时序预测', link: '/api/forecast' },
          ],
        },
        {
          text: '插件 SDK',
          items: [
            { text: 'BasePlugin 接口', link: '/api/plugin-sdk' },
            { text: 'PluginContext', link: '/api/plugin-context' },
          ],
        },
      ],

      '/plugins/': [
        { text: '插件注册表', link: '/plugins/registry' },
        { text: '上架指南', link: '/plugins/submit' },
        { text: '插件开发教程', link: '/plugins/tutorial' },
      ],

      '/community/': [
        { text: '社区与支持', link: '/community/community' },
        { text: '贡献指南', link: '/community/contributing' },
        { text: '行为准则', link: '/community/code-of-conduct' },
        { text: '治理模型', link: '/community/governance' },
        { text: '安全政策', link: '/community/security' },
        { text: '路线图', link: '/community/roadmap' },
        { text: '提问指南', link: '/community/asking' },
        { text: '新手友好任务', link: '/community/good-first-issues' },
      ],
    },

    socialLinks: [
      { icon: 'github', link: 'https://gitee.com/koko0200/glean-chwah' },
    ],

    footer: {
      message: 'MIT Licensed | Copyright © 2026 拾遗团队',
      copyright: 'Powered by VitePress',
    },

    search: {
      provider: 'local',
    },

    outline: {
      level: [2, 3],
    },

    docFooter: {
      prev: '上一页',
      next: '下一页',
    },
  },

  // Mermaid 支持（架构图）
  mermaid: {
    theme: 'default',
  },

  // Markdown 配置
  markdown: {
    theme: {
      light: 'github-light',
      dark: 'github-dark',
    },
    lineNumbers: {
      theme: 'left',
    },
  },
})