'use client';
import { useEffect, useRef } from 'react';

const COLORS = ['#00e8ff', '#8b5cf6', '#e040fb', '#00ff88', '#ff8800', '#4488ff', '#ff3366'];

interface Node {
  x: number; y: number;
  vx: number; vy: number;
  r: number;
  color: string;
  pulse: number;
}

export default function NeuralMesh({ active }: { active: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const nodesRef = useRef<Node[]>([]);
  const rafRef = useRef(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let W = 0, H = 0;
    const resize = () => {
      W = canvas!.width = window.innerWidth;
      H = canvas!.height = window.innerHeight;
    };
    resize();
    window.addEventListener('resize', resize);

    // Init nodes
    const COUNT = Math.min(80, Math.floor((W * H) / 18000));
    const nodes: Node[] = [];
    for (let i = 0; i < COUNT; i++) {
      nodes.push({
        x: Math.random() * W,
        y: Math.random() * H,
        vx: (Math.random() - 0.5) * 0.4,
        vy: (Math.random() - 0.5) * 0.4,
        r: 1 + Math.random() * 1.5,
        color: COLORS[Math.floor(Math.random() * COLORS.length)],
        pulse: Math.random() * Math.PI * 2,
      });
    }
    nodesRef.current = nodes;

    const CONNECT_DIST = 160;
    let frame = 0;

    const draw = () => {
      ctx!.clearRect(0, 0, W, H);
      frame++;
      const speed = active ? 1.8 : 0.6;
      const alpha = active ? 1 : 0.35;
      const connectAlpha = active ? 0.15 : 0.04;

      for (const n of nodes) {
        n.x += n.vx * speed;
        n.y += n.vy * speed;
        n.pulse += 0.02;

        if (n.x < 0 || n.x > W) n.vx *= -1;
        if (n.y < 0 || n.y > H) n.vy *= -1;
      }

      // Draw connections
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const dx = nodes[i].x - nodes[j].x;
          const dy = nodes[i].y - nodes[j].y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          if (dist < CONNECT_DIST) {
            const a = (1 - dist / CONNECT_DIST) * connectAlpha;
            const colorA = nodes[i].color;
            const colorB = nodes[j].color;
            const grad = ctx!.createLinearGradient(nodes[i].x, nodes[i].y, nodes[j].x, nodes[j].y);
            grad.addColorStop(0, colorA.replace(')', `,${a})`).replace('rgb', 'rgba').replace('#', ''));
            // Use hex to rgba conversion
            const rA = parseInt(colorA.slice(1, 3), 16);
            const gA = parseInt(colorA.slice(3, 5), 16);
            const bA = parseInt(colorA.slice(5, 7), 16);
            const rB = parseInt(colorB.slice(1, 3), 16);
            const gB = parseInt(colorB.slice(3, 5), 16);
            const bB = parseInt(colorB.slice(5, 7), 16);
            const lineGrad = ctx!.createLinearGradient(nodes[i].x, nodes[i].y, nodes[j].x, nodes[j].y);
            lineGrad.addColorStop(0, `rgba(${rA},${gA},${bA},${a})`);
            lineGrad.addColorStop(1, `rgba(${rB},${gB},${bB},${a})`);
            ctx!.beginPath();
            ctx!.moveTo(nodes[i].x, nodes[i].y);
            ctx!.lineTo(nodes[j].x, nodes[j].y);
            ctx!.strokeStyle = lineGrad;
            ctx!.lineWidth = 0.5;
            ctx!.stroke();
          }
        }
      }

      // Draw nodes
      for (const n of nodes) {
        const glow = active ? 0.5 + Math.sin(n.pulse) * 0.5 : 0.2;
        const r = parseInt(n.color.slice(1, 3), 16);
        const g = parseInt(n.color.slice(3, 5), 16);
        const b = parseInt(n.color.slice(5, 7), 16);

        // Outer glow
        ctx!.beginPath();
        ctx!.arc(n.x, n.y, n.r * 3 * glow, 0, Math.PI * 2);
        ctx!.fillStyle = `rgba(${r},${g},${b},${0.06 * alpha})`;
        ctx!.fill();

        // Core
        ctx!.beginPath();
        ctx!.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx!.fillStyle = `rgba(${r},${g},${b},${0.6 * alpha})`;
        ctx!.fill();
      }

      // Active pulse waves
      if (active && frame % 60 === 0) {
        const src = nodes[Math.floor(Math.random() * nodes.length)];
        ctx!.beginPath();
        ctx!.arc(src.x, src.y, 3, 0, Math.PI * 2);
        ctx!.fillStyle = `rgba(255,255,255,0.8)`;
        ctx!.fill();
      }

      rafRef.current = requestAnimationFrame(draw);
    };

    rafRef.current = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(rafRef.current);
      window.removeEventListener('resize', resize);
    };
  }, [active]);

  return <canvas ref={canvasRef} className="neural-canvas" />;
}