import {
  adoptTokenizer,
  encodeText,
  getTokenizer,
  listTokenizers,
  trainTokenizer,
  type TokenizerInfo,
  type TokenizerListItem,
} from "@/api/training";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useTrainingStore } from "@/stores/training";
import { useEffect, useState } from "react";

/** 长度分布直方图(纯 div 柱状) */
function LengthHistogram({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data)
    .map(([k, v]) => [Number(k), v] as const)
    .sort((a, b) => a[0] - b[0]);
  const max = Math.max(...entries.map(([, v]) => v), 1);
  return (
    <div className="flex h-16 items-end gap-px">
      {entries.map(([len, count]) => (
        <div
          key={len}
          className="w-3 shrink-0 rounded-t-sm bg-primary/70"
          style={{ height: `${Math.max((count / max) * 100, 4)}%` }}
          title={`长度 ${len}: ${count} 条`}
        />
      ))}
    </div>
  );
}

function StatsView({ info }: { info: TokenizerInfo }) {
  const s = info.stats;
  const [text, setText] = useState("");
  const [encoded, setEncoded] = useState<{ ids: number[]; tokens: string[] } | null>(null);

  return (
    <div className="flex flex-col gap-3 text-sm">
      <div className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
        <div>词表 {s.vocab_size}</div>
        <div>语料 {s.caption_count} 条</div>
        <div>
          截断 {s.truncated} 条({(s.truncation_rate * 100).toFixed(1)}%)
        </div>
        <div>空标注 {s.empty_captions}</div>
      </div>
      <div>
        <div className="mb-1 text-xs text-muted-foreground">长度分布(含 bos/eos)</div>
        <LengthHistogram data={s.length_histogram} />
      </div>
      <div>
        <div className="mb-1 text-xs text-muted-foreground">
          高频 token(未使用 token {s.unused_tokens} 个)
        </div>
        <div className="flex max-h-24 flex-wrap gap-1 overflow-auto">
          {s.top_tokens.slice(0, 30).map(([t, c]) => (
            <span key={t} className="rounded-sm bg-muted px-1.5 py-0.5 text-xs">
              {t.replace(/\n/g, "\\n")} ×{c}
            </span>
          ))}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <input
          className="h-8 flex-1 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
          placeholder="输入提示词,预览编码"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && text && encodeText(info.id, text).then(setEncoded)}
        />
        <Button
          variant="outline"
          size="sm"
          disabled={!text}
          onClick={() => encodeText(info.id, text).then(setEncoded)}
        >
          编码
        </Button>
      </div>
      {encoded && (
        <div className="flex flex-col gap-1 text-xs">
          <div className="break-all text-muted-foreground">ids: {encoded.ids.join(", ")}</div>
          <div className="flex flex-wrap gap-1">
            {encoded.tokens.map((t, i) => (
              <span key={i} className="rounded-sm bg-accent px-1.5 py-0.5">
                {t}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function TrainForm() {
  const { detail, reloadDetail, loadSets } = useTrainingStore();
  const [vocabSize, setVocabSize] = useState(10000);
  const [maxSeqLen, setMaxSeqLen] = useState(16);
  const [minFrequency, setMinFrequency] = useState(2);
  const [tokenizers, setTokenizers] = useState<TokenizerListItem[]>([]);
  const [adoptId, setAdoptId] = useState<number | null>(null);

  useEffect(() => {
    listTokenizers().then(setTokenizers);
  }, []);

  if (!detail) return null;

  const numField = (
    label: string,
    value: number,
    setter: (v: number) => void,
    min: number,
    max: number
  ) => (
    <label className="flex items-center gap-2 text-sm">
      <span className="w-28 shrink-0 text-muted-foreground">{label}</span>
      <input
        type="number"
        className="h-8 w-28 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
        value={value}
        min={min}
        max={max}
        onChange={(e) => setter(Number(e.target.value))}
      />
    </label>
  );

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        {numField("词表大小", vocabSize, setVocabSize, 256, 65536)}
        {numField("最大序列长度", maxSeqLen, setMaxSeqLen, 4, 128)}
        {numField("最小出现次数", minFrequency, setMinFrequency, 1, 1000)}
      </div>
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          disabled={detail.count === 0}
          onClick={() =>
            trainTokenizer(detail.id, {
              vocab_size: vocabSize,
              max_seq_len: maxSeqLen,
              min_frequency: minFrequency,
            })
          }
        >
          开始训练(锁定训练集)
        </Button>
        {tokenizers.length > 0 && (
          <>
            <span className="text-sm text-muted-foreground">或借用已有:</span>
            <select
              className="h-8 rounded-md border bg-background px-2 text-sm"
              value={adoptId ?? ""}
              onChange={(e) => setAdoptId(Number(e.target.value) || null)}
            >
              <option value="">选择分词器</option>
              {tokenizers.map((t) => (
                <option key={t.id} value={t.id}>
                  #{t.id} {t.training_set_name}(词表 {t.vocab_size})
                </option>
              ))}
            </select>
            <Button
              variant="outline"
              size="sm"
              disabled={adoptId == null}
              onClick={async () => {
                if (adoptId == null) return;
                await adoptTokenizer(detail.id, adoptId);
                await Promise.all([reloadDetail(), loadSets()]);
              }}
            >
              借用并锁定
            </Button>
          </>
        )}
      </div>
      {detail.count === 0 && (
        <div className="text-xs text-muted-foreground">训练集为空,先追加图片集</div>
      )}
    </div>
  );
}

/** 分词器卡片:无则训练/借用,有则统计与编码预览 */
export default function TokenizerCard() {
  const { detail } = useTrainingStore();
  const [info, setInfo] = useState<TokenizerInfo | null>(null);

  useEffect(() => {
    setInfo(null);
    if (detail?.tokenizer) getTokenizer(detail.tokenizer.id).then(setInfo);
  }, [detail?.tokenizer]);

  if (!detail) return null;

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">分词器</CardTitle>
        <CardDescription>
          {detail.tokenizer
            ? `#${detail.tokenizer.id} · 训练即锁定,一个训练集对应一个分词器`
            : "未训练;训练或借用后训练集锁定"}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {detail.tokenizer ? (
          info ? (
            <StatsView info={info} />
          ) : (
            <div className="text-sm text-muted-foreground">加载统计中…</div>
          )
        ) : detail.locked ? (
          <div className="text-sm text-muted-foreground">已锁定但无分词器记录</div>
        ) : (
          <TrainForm />
        )}
      </CardContent>
    </Card>
  );
}
