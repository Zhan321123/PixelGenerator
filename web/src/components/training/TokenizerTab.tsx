import {
  adoptTokenizer,
  encodeText,
  getTokenizer,
  listTokenizers,
  retrainTokenizer,
  trainTokenizer,
  type TokenizerInfo,
  type TokenizerListItem,
  type TrainTokenizerParams,
} from "@/api/training";
import Histogram from "@/components/charts/Histogram";
import Dialog, { Field, inputCls } from "@/components/common/Dialog";
import { Button } from "@/components/ui/button";
import { useTrainingStore } from "@/stores/training";
import { useEffect, useState } from "react";

/** 训练/重训共用的参数弹窗 */
function ParamsDialog({
  title,
  desc,
  onSubmit,
  onClose,
}: {
  title: string;
  desc: string;
  onSubmit: (p: TrainTokenizerParams) => Promise<void>;
  onClose: () => void;
}) {
  const [vocabSize, setVocabSize] = useState(10000);
  const [maxSeqLen, setMaxSeqLen] = useState(16);
  const [minFrequency, setMinFrequency] = useState(2);
  const [busy, setBusy] = useState(false);

  return (
    <Dialog title={title} desc={desc} onClose={onClose}>
      <Field label="词汇表大小" hint="实际词表可能小于该值(语料不足时)">
        <input type="number" className={inputCls} min={256} max={65536} value={vocabSize}
          onChange={(e) => setVocabSize(Number(e.target.value))} />
      </Field>
      <Field label="最大序列长度">
        <input type="number" className={inputCls} min={4} max={128} value={maxSeqLen}
          onChange={(e) => setMaxSeqLen(Number(e.target.value))} />
      </Field>
      <Field label="最少出现次数">
        <input type="number" className={inputCls} min={1} max={1000} value={minFrequency}
          onChange={(e) => setMinFrequency(Number(e.target.value))} />
      </Field>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>取消</Button>
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await onSubmit({ vocab_size: vocabSize, max_seq_len: maxSeqLen, min_frequency: minFrequency });
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          开始
        </Button>
      </div>
    </Dialog>
  );
}

/** 借用弹窗:先选训练集,再选其分词器 */
function BorrowDialog({
  onSubmit,
  onClose,
}: {
  onSubmit: (tokenizerId: number) => Promise<void>;
  onClose: () => void;
}) {
  const [tokenizers, setTokenizers] = useState<TokenizerListItem[]>([]);
  const [setId, setSetId] = useState<number | null>(null);
  const [tokId, setTokId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const currentId = useTrainingStore((s) => s.detail?.id);

  useEffect(() => {
    listTokenizers().then((list) => {
      const others = list.filter((t) => t.training_set_id !== currentId);
      setTokenizers(others);
      const first = others[0];
      if (first) {
        setSetId(first.training_set_id);
        setTokId(first.id);
      }
    });
  }, [currentId]);

  const setIds = [...new Set(tokenizers.map((t) => t.training_set_id))];
  const nameOf = (sid: number) => tokenizers.find((t) => t.training_set_id === sid)?.training_set_name;
  const inSet = tokenizers.filter((t) => t.training_set_id === setId);

  return (
    <Dialog title="借用分词器" desc="借用后训练集锁定,与来源训练集共用同一份分词器文件" onClose={onClose} closeOnOverlay>
      {setIds.length === 0 ? (
        <div className="text-sm text-muted-foreground">没有其他训练集训练过分词器</div>
      ) : (
        <>
          <Field label="训练集">
            <select
              className={inputCls + " w-56"}
              value={setId ?? ""}
              onChange={(e) => {
                const sid = Number(e.target.value);
                setSetId(sid);
                setTokId(tokenizers.find((t) => t.training_set_id === sid)?.id ?? null);
              }}
            >
              {setIds.map((sid) => (
                <option key={sid} value={sid}>{nameOf(sid)}</option>
              ))}
            </select>
          </Field>
          <Field label="分词器">
            <select
              className={inputCls + " w-56"}
              value={tokId ?? ""}
              onChange={(e) => setTokId(Number(e.target.value))}
            >
              {inSet.map((t) => (
                <option key={t.id} value={t.id}>
                  #{t.id} 词表 {t.vocab_size} · 长度 {t.max_seq_len}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>取消</Button>
        <Button
          disabled={busy || tokId == null}
          onClick={async () => {
            if (tokId == null) return;
            setBusy(true);
            try {
              await onSubmit(tokId);
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          借用并锁定
        </Button>
      </div>
    </Dialog>
  );
}

/** 已有分词器:描述 + 重训 + 直方图 + 编码测试 */
function StatsView({ info, canRetrain }: { info: TokenizerInfo; canRetrain: boolean }) {
  const detail = useTrainingStore((s) => s.detail)!;
  const [retrainOpen, setRetrainOpen] = useState(false);
  const [text, setText] = useState("");
  const [encoded, setEncoded] = useState<{ ids: number[]; tokens: string[] } | null>(null);
  const s = info.stats;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div className="grid flex-1 grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          <div>实际词表 <span className="font-medium">{s.vocab_size}</span>
            <span className="ml-1 text-xs text-muted-foreground">(申请 {info.vocab_size})</span>
          </div>
          <div>最大序列长度 {info.max_seq_len}</div>
          <div>最少出现次数 {info.min_frequency}</div>
          <div>语料 {s.caption_count} 条</div>
          <div>截断 {s.truncated} 条({(s.truncation_rate * 100).toFixed(1)}%)</div>
          <div>空语料 {s.empty_captions} 条</div>
        </div>
        <Button
          variant="outline"
          size="sm"
          className="ml-4 shrink-0"
          disabled={!canRetrain}
          title={canRetrain ? "重训成功后替换并删除当前分词器(被他集借用时保留)" : "训练集已有模型,重训会使模型失效"}
          onClick={() => setRetrainOpen(true)}
        >
          重新训练
        </Button>
      </div>
      <div>
        <div className="mb-1 text-xs text-muted-foreground">长度分布(含 bos/eos)</div>
        <Histogram
          data={Object.entries(s.length_histogram).map(([k, v]) => [Number(k), v] as const)}
          formatTip={(len, count) => `长度 ${len}: ${count} 条`}
        />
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
          placeholder="输入语句,测试编码"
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
      {retrainOpen && (
        <ParamsDialog
          title="重新训练分词器"
          desc="按当前训练集语料重训;成功后替换并删除当前分词器(被其他训练集借用时保留旧文件)"
          onSubmit={(p) => retrainTokenizer(detail.id, p).then(() => {})}
          onClose={() => setRetrainOpen(false)}
        />
      )}
    </div>
  );
}

/** 分词器页:无则训练/借用,有则统计/重训/编码预览 */
export default function TokenizerTab() {
  const { detail, reloadDetail, loadSets } = useTrainingStore();
  const [info, setInfo] = useState<TokenizerInfo | null>(null);
  const [trainOpen, setTrainOpen] = useState(false);
  const [borrowOpen, setBorrowOpen] = useState(false);

  useEffect(() => {
    setInfo(null);
    if (detail?.tokenizer) getTokenizer(detail.tokenizer.id).then(setInfo);
  }, [detail?.tokenizer]);

  if (!detail) return null;

  if (!detail.tokenizer) {
    return (
      <div className="flex flex-col items-start gap-3">
        <div className="text-sm text-muted-foreground">
          {detail.locked ? "已锁定但无分词器记录" : "尚未训练分词器;训练或借用后训练集锁定"}
        </div>
        {!detail.locked && (
          <div className="flex gap-2">
            <Button size="sm" disabled={detail.count === 0} onClick={() => setTrainOpen(true)}>
              训练分词器
            </Button>
            <Button variant="outline" size="sm" onClick={() => setBorrowOpen(true)}>
              借用分词器
            </Button>
          </div>
        )}
        {!detail.locked && detail.count === 0 && (
          <div className="text-xs text-muted-foreground">训练集为空,先在概览页追加图片集</div>
        )}
        {trainOpen && (
          <ParamsDialog
            title="训练分词器"
            desc="按训练集全部标注训练 BPE;训练开始即锁定训练集"
            onSubmit={(p) => trainTokenizer(detail.id, p).then(() => {})}
            onClose={() => setTrainOpen(false)}
          />
        )}
        {borrowOpen && (
          <BorrowDialog
            onSubmit={async (tokId) => {
              await adoptTokenizer(detail.id, tokId);
              await Promise.all([reloadDetail(), loadSets()]);
            }}
            onClose={() => setBorrowOpen(false)}
          />
        )}
      </div>
    );
  }

  if (!info) return <div className="text-sm text-muted-foreground">加载统计中…</div>;
  return <StatsView info={info} canRetrain={detail.model_count === 0} />;
}
