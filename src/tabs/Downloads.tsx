import type { DashboardData } from '../types';
import { Card } from '../ui';

export default function Downloads({ d }: { d: DashboardData }) {
  const items = d.downloads ?? [];
  const video = items.find((x) => x.kind === 'video');
  return (
    <>
      {video && (
        <Card title={video.title} subtitle={video.note}>
          <video src={video.file} controls preload="metadata" style={{ width: '100%', maxWidth: 900, borderRadius: 8, background: '#000' }} />
        </Card>
      )}
      <div className="grid g2">
        {items.map((x) => (
          <Card key={x.file} title={`${x.kind === 'pdf' ? 'PDF' : 'Video'} · ${x.title}`} subtitle={x.note}>
            <a className="btn primary" href={x.file} target="_blank" rel="noopener">Open {x.kind === 'pdf' ? 'PDF' : 'video'} in a new tab</a>
          </Card>
        ))}
      </div>
      <p className="muted">Files open in a new browser tab; use the browser's own save or print option from there.</p>
    </>
  );
}
