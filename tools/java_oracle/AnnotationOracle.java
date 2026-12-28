import com.sun.net.httpserver.HttpServer;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.IssueValue;
import org.filteredpush.qc.metadata.DwCMetadataDQ;
import org.filteredpush.qc.metadata.util.AnnoSys;
import org.filteredpush.qc.metadata.util.AnnotationSystem;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the offline logic of ISSUE_ANNOTATION_NOTEMPTY (Step 17): reads one JSON object
 * per line ({"op": OP, "args": [...]}) from stdin and writes {"op", "args", "java": [...]}. Ops:
 * ANNOSYS (AnnoSys.isAnnoSys of one string), QUERYABLE (AnnotationSystem.isQueryable), TRIPLETS
 * (AnnoSys.triplets of a JSON array given as text: the triplets as strings), RECORD
 * (AnnoSys.recordAnnotations of a JSON text: [hasAnnotation, size] or ["ERROR"]), COLLECT
 * (AnnotationSystem.collectTargets of a JSON text: [sorted targets, next page] or ["ERROR"]) and
 * WEB (the Test with a Web Annotation system served by an in-process server: args are oa:hasTarget,
 * the system IRI, bdqval:annotationAlertIf and a JSON object of path to {"status", "body"} routes;
 * "{base}" in the system and in the bodies stands for the server's address; [state, value]).
 * The AnnoSys service itself is remote and is not run. Build and run: see README.md.
 */
public class AnnotationOracle {
    @SuppressWarnings("unchecked")
    public static void main(String[] argv) throws Exception {
        PrintStream out = new PrintStream(System.out, false, "UTF-8");
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        JSONParser parser = new JSONParser();
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) continue;
            JSONObject row = (JSONObject) parser.parse(line);
            String op = (String) row.get("op");
            JSONArray args = (JSONArray) row.get("args");
            String[] a = new String[args.size()];
            for (int i = 0; i < a.length; i++) a[i] = (String) args.get(i);
            JSONArray java = new JSONArray();
            try {
                switch (op) {
                    case "ANNOSYS":
                        java.add(AnnoSys.isAnnoSys(a[0]));
                        break;
                    case "QUERYABLE":
                        java.add(AnnotationSystem.isQueryable(a[0]));
                        break;
                    case "TRIPLETS": {
                        List<?> occurrences = (List<?>) AnnotationSystem.parse(a[0]);
                        for (AnnoSys.Triplet t : AnnoSys.triplets(occurrences)) java.add(t.toString());
                        break;
                    }
                    case "RECORD": {
                        AnnoSys.RecordAnnotations r = AnnoSys.recordAnnotations(AnnotationSystem.parse(a[0]));
                        java.add(r.hasAnnotation);
                        java.add(r.size);
                        break;
                    }
                    case "COLLECT": {
                        Set<String> targets = new TreeSet<String>();
                        Object next = AnnotationSystem.collectTargets(AnnotationSystem.parse(a[0]), targets);
                        JSONArray list = new JSONArray();
                        list.addAll(targets);
                        java.add(list);
                        java.add(next);
                        break;
                    }
                    case "WEB":
                        web(a, java);
                        break;
                    default:
                        throw new IllegalArgumentException(op);
                }
            } catch (Exception e) {
                java = new JSONArray();
                java.add("ERROR");
            }
            JSONObject result = new JSONObject();
            result.put("op", op);
            result.put("args", args);
            result.put("java", java);
            out.println(result.toJSONString());
            out.flush();
        }
    }

    @SuppressWarnings("unchecked")
    private static void web(String[] a, JSONArray java) throws Exception {
        JSONObject routes = (JSONObject) AnnotationSystem.parse(a[3]);
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String base = "http://127.0.0.1:" + server.getAddress().getPort();
        for (Object key : routes.keySet()) {
            JSONObject route = (JSONObject) routes.get(key);
            int status = ((Number) route.get("status")).intValue();
            byte[] body = ((String) route.get("body")).replace("{base}", base).getBytes(StandardCharsets.UTF_8);
            server.createContext((String) key, exchange -> {
                exchange.getResponseHeaders().add("Content-Type", "application/ld+json");
                exchange.sendResponseHeaders(status, body.length == 0 ? -1 : body.length);
                if (body.length > 0) exchange.getResponseBody().write(body);
                exchange.close();
            });
        }
        server.start();
        try {
            String system = a[1] == null ? null : a[1].replace("{base}", base);
            DQResponse<IssueValue> r = DwCMetadataDQ.issueAnnotationNotempty(a[0], system, a[2]);
            java.add(r.getResultState().getLabel());
            java.add(r.getValue() == null ? null : r.getValue().getLabel());
        } finally {
            server.stop(0);
        }
    }
}
