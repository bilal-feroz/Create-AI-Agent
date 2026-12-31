import { Inbox } from "@/components/inbox";
import { MyNeeds, Work } from "@/components/participant";
import { Screen } from "@/components/screen";

export default function Page() {
  return (
    <Screen role="recipient">
      <Work />
      <MyNeeds />
      <Inbox />
    </Screen>
  );
}
