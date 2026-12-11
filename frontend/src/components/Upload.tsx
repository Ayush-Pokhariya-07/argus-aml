import { useCallback, useState, useRef } from "react";
import { Upload as UploadIcon, FileText, AlertCircle } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

interface UploadProps {
  onUpload: (file: File) => void;
  loading: boolean;
  fullscreen?: boolean;
}

const Upload = ({ onUpload, loading, fullscreen = false }: UploadProps) => {
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const validateAndUpload = useCallback(
    (file: File) => {
      setError(null);
      if (!file.name.endsWith(".csv")) {
        setError("Only CSV files are accepted.");
        return;
      }
      if (file.size > 50 * 1024 * 1024) {
        setError("File exceeds 50MB limit.");
        return;
      }
      setFileName(file.name);
      onUpload(file);
    },
    [onUpload]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const file = e.dataTransfer.files[0];
      if (file) validateAndUpload(file);
    },
    [validateAndUpload]
  );

  const handleChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (file) validateAndUpload(file);
    },
    [validateAndUpload]
  );

  const iconSize = fullscreen ? "w-12 h-12" : "w-8 h-8";
  const padding   = fullscreen ? "p-12" : "p-6";

  return (
    <Card className="bg-card border-border">
      <div
        className={`relative flex flex-col items-center justify-center gap-3 ${padding} border-2 border-dashed rounded-lg cursor-pointer transition-colors ${
          dragOver
            ? "border-primary bg-primary/5"
            : "border-border hover:border-muted-foreground"
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv"
          onChange={handleChange}
          className="hidden"
        />
        {loading ? (
          <>
            <FileText className={`${iconSize} text-primary animate-pulse-subtle`} />
            <span className="text-xs text-muted-foreground">Analyzing {fileName}...</span>
            <Progress className="w-full h-1" value={undefined} />
          </>
        ) : (
          <>
            <UploadIcon className={`${iconSize} text-muted-foreground`} />
            <div className="text-center">
              <p className={`${fullscreen ? "text-base" : "text-sm"} text-foreground font-medium`}>
                Drop transaction CSV here
              </p>
              <p className="text-xs text-muted-foreground mt-1">or click to browse · max 50 MB</p>
            </div>
          </>
        )}
      </div>
      {error && (
        <div className="flex items-center gap-2 px-4 py-2 mt-2 text-xs text-risk-critical">
          <AlertCircle className="w-3.5 h-3.5" />
          {error}
        </div>
      )}
    </Card>
  );
};

export default Upload;
