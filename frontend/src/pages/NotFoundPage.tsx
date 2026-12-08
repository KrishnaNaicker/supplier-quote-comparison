import { ErrorPanel } from '../components/PageStatus'

export function NotFoundPage() {
  return (
    <div className="page">
      <ErrorPanel title="Page not found" message="There is nothing at this address." backLink />
    </div>
  )
}
