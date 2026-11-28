export default function GlassPanel({ title, action, children, className = "" }) {
  return (
    <div className={`gadget ${className}`}>
      <div className="gadget-titlebar">
        <span className="gadget-title">{title}</span>
        {action}
      </div>
      <div className="gadget-body">{children}</div>
    </div>
  );
}
