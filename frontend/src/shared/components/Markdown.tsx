import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { cn } from '@/shared/lib/utils'

/**
 * Renders lesson Markdown safely (SPEC FIX-21): raw HTML in the source is dropped, not
 * rendered, and react-markdown's default URL transform strips javascript: and similar links.
 */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn('prose-lms', className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer nofollow" />,
          img: ({ node: _node, alt, ...props }) => <img {...props} alt={alt ?? ''} loading="lazy" referrerPolicy="no-referrer" />,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}
