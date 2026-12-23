import { BadGatewayException, Injectable } from '@nestjs/common';

@Injectable()
export class AgentService {
  private readonly base = process.env.AGENT_URL ?? 'http://localhost:8000';

  async call(method: 'GET' | 'POST', path: string, body?: unknown, timeoutMs = 190_000): Promise<any> {
    let res: Response;
    try {
      res = await fetch(this.base + path, {
        method, signal: AbortSignal.timeout(timeoutMs),
        headers: { 'content-type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (e) {
      const slow = e instanceof Error && e.name === 'TimeoutError';
      throw new BadGatewayException(slow ? 'The research service took too long to answer.' : 'The research service cannot be reached.');
    }
    const data: any = await res.json().catch(() => null);
    if (!res.ok || !data) throw new BadGatewayException(typeof data?.detail === 'string' ? data.detail : `The research service answered ${res.status}.`);
    return data;
  }
}
