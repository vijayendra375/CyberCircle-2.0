import { redirect } from "next/navigation";

/** `/workspace` is the shell that already wraps every signed-in page. */
export default function WorkspaceIndexPage() {
  redirect("/");
}
