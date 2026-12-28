import { report } from "./report";
import Workspace from "./workspace";

export default function Home() {
  return <Workspace report={report} />;
}
