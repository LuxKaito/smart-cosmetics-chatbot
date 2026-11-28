import { getAppointment } from "@/lib/server";

/** Sends the customer to Google Calendar with this appointment filled in. */
export async function GET(_request: Request, { params }: RouteContext<"/appointments/[id]/gcal">) {
  const { id } = await params;
  const result = await getAppointment(id);
  if (!result.ok) return new Response(result.error.message, { status: result.status });
  return Response.redirect(result.data.gcal_url, 302);
}
