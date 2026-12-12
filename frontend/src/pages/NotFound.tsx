import { Link } from "react-router-dom";
import { Button, PageHeader } from "../components/ui";
import { Icon } from "../components/Icons";

export default function NotFound() {
  return (
    <div>
      <PageHeader eyebrow="404" title="Page not found" description="That route does not exist in this workspace." />
      <Link to="/dashboard">
        <Button variant="primary" icon={<Icon name="arrowLeft" />}>
          Back to dashboard
        </Button>
      </Link>
    </div>
  );
}
