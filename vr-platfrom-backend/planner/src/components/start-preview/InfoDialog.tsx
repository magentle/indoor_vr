import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';

export default function InfoDialog({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return (
    <dialog ref={dialog} className="sp-dialog" aria-labelledby="sp-dialog-title" onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="sp-dialog-content">
        <header><span className="sp-kicker">SMARTLAYOUT / GUIDE</span><button type="button" className="sp-icon-button" aria-label="关闭说明" onClick={onClose}><X size={20} /></button></header>
        <h2 id="sp-dialog-title">{title}</h2>
        {children}
        <button type="button" className="sp-button sp-button-primary" onClick={onClose}>明白了</button>
      </div>
    </dialog>
  );
}
