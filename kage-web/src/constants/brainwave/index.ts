import {
  benefitIcon1,
  benefitIcon2,
  benefitIcon3,
  benefitIcon4,
  benefitImage2,
  chromecast,
  disc02,
  discordBlack,
  facebook,
  figma,
  file02,
  framer,
  homeSmile,
  instagram,
  notification2,
  notification3,
  notification4,
  notion,
  photoshop,
  plusSquare,
  protopie,
  raindrop,
  recording01,
  recording03,
  roadmap1,
  roadmap2,
  roadmap3,
  roadmap4,
  searchMd,
  slack,
  sliders04,
  telegram,
  twitter,
  yourlogo,
} from "@/lib/brainwave/assets";

import { links } from "@/config/brainwave";

export const KAGE_TAGLINE =
  "Knowledge-Guided Agentic Governance Engine";

export const navigation = [
  { id: "0", title: "Features", url: "#features" },
  { id: "1", title: "Architecture", url: "#architecture" },
  { id: "2", title: "Routes", url: "#routes" },
  { id: "3", title: "Impact", url: "#impact" },
  {
    id: "4",
    title: "Launch console",
    url: links.console,
    onlyMobile: true,
  },
];

export const heroRotating = [
  "Environmental Monitoring",
  "Guarded Health Guidance",
  "Visual Scene Analysis",
  "Agent Orchestration",
  "Caregiver Dashboards",
];

export const heroIcons = [homeSmile, file02, searchMd, plusSquare];
export const notificationImages = [notification4, notification3, notification2];
export const companyLogos = [yourlogo, yourlogo, yourlogo, yourlogo, yourlogo];

export const brainwaveServices = [
  "ELSA environmental telemetry",
  "Guarded health routing",
  "LLaVA scene understanding",
];

export const brainwaveServicesIcons = [
  recording03,
  recording01,
  disc02,
  chromecast,
  sliders04,
];

export const roadmap = [
  {
    id: "0",
    title: "ELSA sensor integration",
    text: "Live temperature, humidity, PM, CO₂, and TVOC from ESP32 edge node.",
    date: "2025",
    status: "done",
    imageUrl: roadmap1,
    colorful: true,
  },
  {
    id: "1",
    title: "Six-route classifier",
    text: "Paper-aligned routing: environmental, guarded health, VLM, web, dashboard, general.",
    date: "2026",
    status: "done",
    imageUrl: roadmap2,
  },
  {
    id: "2",
    title: "Caregiver web console",
    text: "Next.js dashboard with chat, tools, camera, sensors, and audit log.",
    date: "2026",
    status: "progress",
    imageUrl: roadmap3,
  },
  {
    id: "3",
    title: "Prototypes for Humanity",
    text: "Summit demo — governed agentic eldercare for aging-in-place impact.",
    date: "Nov 2026",
    status: "progress",
    imageUrl: roadmap4,
  },
];

export const collabText =
  "Four-tier edge architecture from embodied sensing to caregiver transparency.";

export const collabContent = [
  { id: "0", title: "ELSA sensing tier", text: collabText },
  { id: "1", title: "Agent orchestration" },
  { id: "2", title: "Governed tool use" },
];

export const collabApps = [
  { id: "0", title: "Figma", icon: figma, width: 26, height: 36 },
  { id: "1", title: "Notion", icon: notion, width: 34, height: 36 },
  { id: "2", title: "Slack", icon: slack, width: 34, height: 35 },
  { id: "3", title: "Photoshop", icon: photoshop, width: 34, height: 34 },
  { id: "4", title: "Protopie", icon: protopie, width: 34, height: 34 },
  { id: "5", title: "Framer", icon: framer, width: 26, height: 34 },
  { id: "6", title: "Raindrop", icon: raindrop, width: 38, height: 32 },
  { id: "7", title: "Discord", icon: discordBlack, width: 36, height: 28 },
];

export const pricing = [
  {
    id: "0",
    title: "Environmental",
    description: "Live ELSA sensor queries with measured JSON values only.",
    price: "01",
    features: [
      "Temperature, humidity, PM2.5, CO₂ readings",
      "No LLM-invented room conditions",
      "Stale-data indicators for caregivers",
    ],
    premium: false,
  },
  {
    id: "1",
    title: "Guarded Health",
    description: "MedLlama2 with disclaimers — information, not diagnosis.",
    price: "02",
    features: [
      "Medical guardrails on every response",
      "Emergency escalation language",
      "Route visible in audit log",
    ],
    premium: true,
  },
  {
    id: "2",
    title: "Visual VLM",
    description: "LLaVA scene summaries from local camera feeds.",
    price: "03",
    features: [
      "Camera capture and frame analysis",
      "Consent-aware vision routing",
      "YOLO + anomaly detection tools",
    ],
    premium: false,
  },
];

export const benefits = [
  {
    id: "0",
    title: "Live environmental comfort",
    text: "ELSA delivers measured temperature, humidity, CO₂, and particulate readings.",
    backgroundUrl: "/assets/benefits/card-1.svg",
    iconUrl: benefitIcon1,
    imageUrl: benefitImage2,
  },
  {
    id: "1",
    title: "Guarded health information",
    text: "Medical routing with disclaimers and no autonomous clinical decisions.",
    backgroundUrl: "/assets/benefits/card-2.svg",
    iconUrl: benefitIcon2,
    imageUrl: benefitImage2,
    light: true,
  },
  {
    id: "2",
    title: "Local edge intelligence",
    text: "Ollama Llama3, MedLlama2, and LLaVA run on-device for privacy.",
    backgroundUrl: "/assets/benefits/card-3.svg",
    iconUrl: benefitIcon3,
    imageUrl: benefitImage2,
  },
  {
    id: "3",
    title: "Agentic orchestration",
    text: "Six-route classifier selects governed tools per caregiver intent.",
    backgroundUrl: "/assets/benefits/card-4.svg",
    iconUrl: benefitIcon4,
    imageUrl: benefitImage2,
    light: true,
  },
  {
    id: "4",
    title: "Caregiver transparency",
    text: "Every turn logs route, tools used, and audit metadata.",
    backgroundUrl: "/assets/benefits/card-5.svg",
    iconUrl: benefitIcon1,
    imageUrl: benefitImage2,
  },
  {
    id: "6",
    title: "Multimodal awareness",
    text: "Chat, camera, voice, web search, and anomaly detection unified.",
    backgroundUrl: "/assets/benefits/card-6.svg",
    iconUrl: benefitIcon2,
    imageUrl: benefitImage2,
  },
];

export const socials = [
  { id: "0", title: "Twitter", iconUrl: twitter, url: "https://x.com" },
  { id: "1", title: "Instagram", iconUrl: instagram, url: "https://instagram.com" },
  { id: "2", title: "Telegram", iconUrl: telegram, url: "https://telegram.org" },
  { id: "3", title: "Facebook", iconUrl: facebook, url: "https://facebook.com" },
];
