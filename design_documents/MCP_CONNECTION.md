# Stitch MCP & Antigravity IDE Integration Guide

## 1. Purpose of Stitch MCP in Timemap
You have **Stitch MCP** connected to **Antigravity IDE**. Stitch MCP acts as the visual UI bridge—allowing Gemini Neon to inspect, generate, and refine Neumorphic UI components that match your reference layout and `DESIGN.md` tokens.

## 2. Recommended Antigravity Prompt Workflow
When prompting Antigravity IDE to build screens, use these structured prompts so the models invoke Stitch MCP automatically:

### Step A — Generate Base Neumorphic Theme & Layout Shell
> *"Read `DESIGN.md` and `AGENTS.md`. Use Stitch MCP to generate the Timemap app shell with a left sidebar (`#F4F6FA` canvas, `#1B3863` active pill, `#00D2FF` accent dot), top breadcrumb header, and reusable Neumorphic components (`NeuCard`, `NeuButton`, `NeuInput`, `StatusBadge`)."*

### Step B — Build Each Core Screen via Stitch MCP
1. **Dashboard:** *"Using Stitch MCP and `DESIGN.md`, build the Timemap Dashboard matching the 4-card KPI row (Hours Logged, Pending Approval, Leave Balance, Utilization), Weekly Hours bar chart, Upcoming Holidays list, and Recent Timesheets table."*
2. **Weekly Timesheet Grid:** *"Using Stitch MCP, build the Weekly Timesheet grid with Fortnight Progress bar (`#00D2FF` fill), period switcher, Project/Code rows, Mon–Sun inset numeric inputs, live auto-calculated row/column totals, Save Draft, and Submit for Approval buttons."*
3. **Leave & Holidays:** *"Using Stitch MCP, build the Leave and Holidays page with Annual/Casual/Sick leave balance cards, Apply Leave modal, Leave Requests table, and interactive monthly calendar."*
4. **Approvals & Admin Thresholds:** *"Using Stitch MCP, build the Approvals and Adjustments view with Pending Submissions queue, Timesheet Details card, Mandatory Comment adjustment box, and Admin Configurable Thresholds panel."*

## 3. Verifying MCP Health in Antigravity
- Ensure Stitch MCP server status shows **Connected (Green)** in Antigravity IDE's MCP panel before running UI generation prompts.
- Always instruct Gemini Neon to output clean **React + TypeScript + Tailwind CSS** code wired to `/src/api/` services rather than static dummy HTML.
