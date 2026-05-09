# Implementation Plan - CommunityAI

Building a modern, AI-powered community assistance web application to help citizens find government schemes and job opportunities.

## User Review Required

> [!IMPORTANT]
> **TailwindCSS Version**: I plan to use **TailwindCSS v4** for the latest features and performance. Please let me know if you prefer v3 or another specific version.

> [!NOTE]
> **Design Direction**: I will implement a "Google-inspired Glassmorphism" aesthetic, combining clean typography and whitespace with modern frosted-glass effects and vibrant accents.

## Proposed Changes

### Project Setup
#### [NEW] [Project Structure]
I will initialize a Next.js 14+ (App Router) project with TypeScript and TailwindCSS.

- `app/`: Routing and page components.
- `components/ui/`: Reusable primitive components (Button, Card, Input).
- `components/dashboard/`: Dashboard-specific components (Chat, Profile, Results).
- `components/landing/`: Landing page sections (Hero, Features).
- `lib/`: Mock data, types, and utility functions.
- `public/`: Assets and generated images.

---

### Core UI Components
#### [NEW] [Design System]
- **Colors**: Deep indigo/violet for "AI/Futuristic" feel, mixed with Google-clean white/gray.
- **Glassmorphism**: Tailwind classes like `bg-white/10 backdrop-blur-md border-white/20`.
- **Animations**: `framer-motion` for page transitions and card hover effects.

---

### Page Implementations

#### [NEW] `app/page.tsx` (Landing Page)
- **Hero Section**: High-impact typography with "Find Government Schemes and Jobs with AI".
- **Feature Grid**: Interactive cards for AI Eligibility, Job Engine, etc.
- **How It Works**: A clean, numbered step-by-step section.

#### [NEW] `app/dashboard/page.tsx` (AI Assistant)
- **Layout**: Sidebar with navigation + Main chat/results area.
- **Chat Interface**: A sleek, message-based UI with loading indicators and voice input icons.
- **Profile Sidebar**: An integrated form to collect user metadata (Age, State, Skills, etc.).

#### [NEW] `components/dashboard/ResultsSection.tsx`
- Grid display for Schemes and Jobs using the requested details (Skill Match %, Eligibility, etc.).

#### [NEW] `components/dashboard/WorkflowDiagram.tsx`
- A visual "Flow" diagram using SVG and Framer Motion to show the Multi-Agent process.

---

### Extra Features
- **Dark/Light Mode**: Integrated using `next-themes`.
- **Loading States**: Shimmer effects for cards and pulsing AI icons.
- **Toasts**: `sonner` or `react-hot-toast` for notifications.

## Verification Plan

### Automated Tests
- I will use the browser tool to verify responsive layouts across mobile and desktop.
- Verify that the chat interface scrolls correctly and inputs are handled.

### Manual Verification
- User can interact with the mock Chat and Profile form to see real-time updates in the "Results" section.
- Verify that the Dark/Light mode toggle transitions smoothly.
