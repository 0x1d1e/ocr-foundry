import * as Select from '@radix-ui/react-select';
import { useRef, useState, type ReactNode } from 'react';
import { flushSync } from 'react-dom';

interface StudioSelectProps {
  value: string | number | undefined;
  onValueChange: (value: string) => void;
  children: ReactNode;
  id?: string;
  'aria-label': string;
  className?: string;
  disabled?: boolean;
  placeholder?: string;
}

// Radix reserves the empty key for its placeholder. Prefix every actual option.
function optionKey(value: string | number) {
  return `:${value}`;
}

function inertStudioBackground(popup: HTMLDivElement | null) {
  // Radix also attaches this ref to a detached options fragment while closed.
  if (!popup?.isConnected) return;
  const app = popup.ownerDocument.getElementById('root');
  if (!app || app.contains(popup) || !('inert' in app)) return;
  const previousInert = app.inert;
  app.inert = true;
  return () => { app.inert = previousInert; };
}

export function StudioSelect({
  value, onValueChange, children, id, 'aria-label': ariaLabel, className,
  disabled, placeholder,
}: StudioSelectProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const tabbingOut = useRef(false);

  return (
    <Select.Root
      value={value === undefined ? '' : optionKey(value)}
      onValueChange={(key) => onValueChange(key.slice(1))}
      disabled={disabled}
      open={open}
      onOpenChange={setOpen}
    >
      <Select.Trigger
        ref={triggerRef}
        type="button"
        id={id}
        aria-label={ariaLabel}
        className={className ? `studio-select-trigger ${className}` : 'studio-select-trigger'}
      >
        <span className="studio-select-value"><Select.Value placeholder={placeholder} /></span>
        <Select.Icon className="studio-select-chevron"><span /></Select.Icon>
      </Select.Trigger>
      <Select.Portal>
        <Select.Content
          ref={inertStudioBackground}
          aria-label={ariaLabel}
          className="studio-select-content"
          position="popper"
          align="start"
          sideOffset={4}
          collisionPadding={8}
          onKeyDownCapture={(event) => {
            if (event.key !== 'Tab' || event.altKey || event.ctrlKey || event.metaKey) return;
            // Close the focus scope so native Tab traversal starts at the trigger.
            event.stopPropagation();
            tabbingOut.current = true;
            flushSync(() => setOpen(false));
            triggerRef.current?.focus({ preventScroll: true });
          }}
          onCloseAutoFocus={(event) => {
            if (tabbingOut.current) {
              event.preventDefault();
              tabbingOut.current = false;
            }
          }}
        >
          <Select.Viewport className="studio-select-viewport">{children}</Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}

export function StudioSelectOption({ value, children, disabled }: {
  value: string | number;
  children: ReactNode;
  disabled?: boolean;
}) {
  return (
    <Select.Item className="studio-select-option" value={optionKey(value)} disabled={disabled}>
      <Select.ItemText>{children}</Select.ItemText>
      <Select.ItemIndicator className="studio-select-check" aria-hidden="true">✓</Select.ItemIndicator>
    </Select.Item>
  );
}

export function StudioSelectGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Select.Group className="studio-select-group">
      <Select.Label className="section-label studio-select-label">{label}</Select.Label>
      {children}
    </Select.Group>
  );
}
