import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'WHOAMISecAI JARVIS v6.0', description: 'Autonomous Agent Framework · 500+ Phases · 1000+ Pipelines · 500+ Agents · 300+ Subagents' };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><body>{children}</body></html>);
}